
import sqlite3
import logging
logger = logging.getLogger(__name__)
logger.info(f'Started in {__name__}')

import time
from datetime import datetime

from curl_cffi import requests as cffi_requests
from bs4 import BeautifulSoup

import json
from decimal import Decimal, InvalidOperation
import configparser

from server.headers_generator import generate_headers
from server.db import add_price_history, get_db, update_item

running = False

def suru_scrape_task(): #TODO: also need to implement cleaner usage
	"""Scrape every wishlist row. Must run inside a Flask app context.

	Returns False if a scrape is already in progress, else a dict of counts:
	{"total", "updated", "failed"}."""
	global running
	if running: return False
	running = True
	try:
		return _scrape_all(get_db())
	finally:
		running = False


def _scrape_all(db):

	config = configparser.ConfigParser()
	config.read('config.ini')
	C_WAIT = float(config['settings']['waitTime'])

	items = db.execute("SELECT id, url FROM wishlist").fetchall()
	counts = {"total": len(items), "updated": 0, "failed": 0}

	for id, url in items:
		time.sleep(C_WAIT)
		try:
			soup = getSoup(url) # 1: pull page
			scraped = suruSchemaScrape(soup) if soup else None # 2: parse JSON-LD Product block
			if not scraped:
				counts["failed"] += 1
				continue

			SuruID, name, price, availability, inStockStamp, description, image = scraped
			now = datetime.now()
			checked = now.strftime("%m/%d/%Y %H:%M")

			logging.info(f"Item {id} stats: {SuruID, name, price, availability}")
			update_item(
				id,
				SuruID=SuruID,
				name=name,
				price=price, # None (no price on the page) keeps the last known price
				availability=availability,
				# "Last seen" only moves while the item is in stock
				dateLastSeen=now.strftime("%m/%d/%Y") if inStockStamp else None,
				timeLastSeen=now.strftime("%H:%M") if inStockStamp else None,
				lastChecked=checked,
			)
			if price is not None:
				add_price_history(id, SuruID, price, availability, checked)
			counts["updated"] += 1

		except Exception as e:
			# One bad page shouldn't stop the rest of the wishlist from updating.
			logging.error(f"Error scraping {url}:{e}")
			counts["failed"] += 1

	return counts

# --- Fetching -----------------------------------------------------------------------------
# curl_cffi impersonates a real Chrome build at the TLS (JA3/JA4) and HTTP/2 level, which plain
# `requests` can't. One shared Session keeps cookies and connections between pages, like a browser
# tab would. Target and timeout come from config.ini [scraper].

_session = None


def _scraper_settings():
	config = configparser.ConfigParser()
	config.read('config.ini')
	section = config['scraper'] if config.has_section('scraper') else {}
	return section.get('impersonate', 'chrome'), float(section.get('timeout', 15))


def get_session():
	global _session
	if _session is None:
		impersonate, _ = _scraper_settings()
		_session = cffi_requests.Session(impersonate=impersonate)
		logging.info(f"Scraper session impersonating {impersonate}")
	return _session


def reset_session():
	"""Drop the shared session (e.g. after config changes); the next fetch makes a new one."""
	global _session
	if _session is not None:
		_session.close()
	_session = None


def _is_challenge(response):
	# Cloudflare's interstitial ("Just a moment...") comes back as 403/503 with this header or title.
	if response.headers.get("cf-mitigated") == "challenge":
		return True
	return response.status_code in (403, 503) and "Just a moment" in response.text[:2000]


def getSoup(url:str):
	_, timeout = _scraper_settings()
	try:
		response = get_session().get(url, timeout=timeout, headers=generate_headers(url))
	except cffi_requests.RequestsError as e:
		logging.error(f"FAILED TO LOCATE SOUP: request error for {url}: {e}")
		return None

	if response.status_code != 200:
		reason = "Cloudflare challenge" if _is_challenge(response) else f"HTTP {response.status_code}"
		logging.error(f"FAILED TO LOCATE SOUP: {reason} for {url}")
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
