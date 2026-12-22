
import sqlite3
import logging
logger = logging.getLogger(__name__)
logger.info(f'Started in {__name__}')

import time
from datetime import datetime

import requests
from bs4 import BeautifulSoup

import json
from decimal import Decimal, InvalidOperation
import configparser

from server.headers_generator import generate_headers
from server.db import get_db, update_item

running = False

def suru_scrape_task(): #TODO: also need to implement cleaner usage
	"""Scrape every wishlist row. Must run inside a Flask app context.

	Returns False if a scrape is already in progress."""
	global running
	if running: return False
	running = True
	try:
		_scrape_all(get_db())
	finally:
		running = False
	return True


def _scrape_all(db):

	config = configparser.ConfigParser()
	config.read('config.ini')
	C_WAIT = float(config['settings']['waitTime'])

	items = db.execute("SELECT id, url FROM wishlist").fetchall()

	for id, url in items:
		time.sleep(C_WAIT)
		try:
			soup = getSoup(url) # 1: pull page

			if not soup: continue # 2: check if pull successful

			scraped = suruSchemaScrape(soup)
			if not scraped: continue
			SuruID, name, price, availability, dateLastSeen, description, image = scraped
			
			logging.info(f"Current item stats: {SuruID, name, price, availability, dateLastSeen, description, image}")
			logging.info(f"We are inserting it into location {id}")
			update_item(id, SuruID, name, price, availability, dateLastSeen, description, image)
			
		except Exception as e:
			logging.error(f"Error scraping {url}:{e}")
			break

# DONE: 
def getSoup(url:str):
	spoof = generate_headers()
	
	response = requests.get(url, timeout=10, headers=spoof)
	if response.status_code != 200:
		logging.error(f"FAILED TO LOCATE SOUP: {response.status_code}") 
		return None
	return BeautifulSoup(response.content, "lxml")

def _iter_json_ld_nodes(data):
	# EN pages hold a single JSON-LD object; JP pages wrap it in a list. Also accept @graph.
	if isinstance(data, list):
		for node in data:
			yield from _iter_json_ld_nodes(node)
	elif isinstance(data, dict):
		yield data
		if isinstance(data.get("@graph"), list):
			yield from _iter_json_ld_nodes(data["@graph"])


def _find_product(soup:BeautifulSoup):
	# Several ld+json script tags exist (e.g. BreadcrumbList); return the Product one.
	for script_tag in soup.find_all("script", type="application/ld+json"):
		try:
			data = json.loads(script_tag.string or "")
		except json.JSONDecodeError:
			logging.error("Error decoding json")
			continue

		for node in _iter_json_ld_nodes(data):
			if "Product" in str(node.get("@type", "")):
				return node
	return None


def _clean_text(value):
	# JP text often ends in full-width spaces (U+3000); str.strip() removes those too.
	if value is None:
		return None
	value = str(value).strip()
	return value or None


def _parse_price(value):
	# EN gives a number, JP a string like "2500". Whole amounts become int (schema column is INTEGER).
	if value is None or value == "":
		return None
	try:
		price = Decimal(str(value).replace(",", ""))
	except InvalidOperation:
		return None
	return int(price) if price == price.to_integral_value() else float(price)


def _is_in_stock(availability):
	return availability is not None and "InStock" in str(availability)


def _pick_offer(offers):
	# EN: a single Offer object. JP: a list of Offers. Prefer in-stock offers, then the cheapest.
	if isinstance(offers, dict):
		offers = [offers]
	offers = [offer for offer in (offers or []) if isinstance(offer, dict)]
	if not offers:
		return {}

	def sort_key(offer):
		price = _parse_price(offer.get("price"))
		return (not _is_in_stock(offer.get("availability")), price is None, price or 0)

	return min(offers, key=sort_key)


def suruSchemaScrape(soup:BeautifulSoup): # Compliant with surugaya US and JP site
	product = _find_product(soup)
	if product is None: logging.error("RETURNING: INVALID SCRIPT"); return None

	offer = _pick_offer(product.get("offers"))

	SuruID = _clean_text(product.get("productID"))
	name = _clean_text(product.get("name"))
	price = _parse_price(offer.get("price"))
	availability = offer.get("availability") or None
	dateLastSeen = None

	if _is_in_stock(availability):
		dateLastSeen = datetime.now().strftime("%m/%d/%Y %H:%M")

	release_date = _clean_text(product.get("releaseDate"))

	description = _clean_text(product.get("description"))
	image = product.get("image") or None
	if isinstance(image, list):
		image = image[0] if image else None

	return SuruID, name, price, availability, dateLastSeen, description, image
	# head > script (type = application/ld+json") > Product
