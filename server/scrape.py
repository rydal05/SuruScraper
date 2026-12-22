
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

import click

from server.debug_capture import save_response
from server.headers_generator import generate_headers
from server.db import add_price_history, get_db, update_item

running = False

def suru_scrape_task(trigger="manual"): #TODO: also need to implement cleaner usage
	"""Scrape every wishlist row. Must run inside a Flask app context.

	Returns False if a scrape is already in progress, else a dict of counts:
	{"total", "updated", "failed"}."""
	global running
	if running:
		logger.warning(f"{trigger.capitalize()} scrape skipped: a scrape is already running")
		return False
	running = True
	started = time.monotonic()
	try:
		counts = _scrape_all(get_db(), trigger)
	except Exception:
		logger.exception(f"{trigger.capitalize()} scrape crashed")
		raise
	finally:
		running = False

	logger.info(
		f"{trigger.capitalize()} scrape finished in {time.monotonic() - started:.1f}s: "
		f"{counts['updated']} updated, {counts['failed']} failed, {counts['total']} total"
	)
	return counts


def _fmt_price(price):
	return "N/A" if price in (None, 0) else price


def _scrape_all(db, trigger="manual"):

	config = configparser.ConfigParser()
	config.read('config.ini')
	C_WAIT = float(config['settings']['waitTime'])

	items = db.execute("SELECT id, url, name, price FROM wishlist ORDER BY id").fetchall()
	counts = {"total": len(items), "updated": 0, "failed": 0}
	total = len(items)
	logger.info(
		f"{trigger.capitalize()} scrape started: {total} items, {C_WAIT}s between requests, "
		f"impersonating {_scraper_settings()[0]}"
	)

	for index, (id, url, old_name, old_price) in enumerate(items, start=1):
		tag = f"[{index}/{total}]"
		time.sleep(C_WAIT)
		try:
			soup = getSoup(url, tag) # 1: pull page
			scraped = suruSchemaScrape(soup) if soup else None # 2: parse JSON-LD Product block
			if not scraped:
				counts["failed"] += 1
				logger.warning(f"{tag} Skipped item {id}: nothing updated (see above)")
				continue

			SuruID, name, price, availability, inStockStamp, description, image = scraped
			now = datetime.now()
			checked = now.strftime("%m/%d/%Y %H:%M")

			logger.debug(f"{tag} Parsed: {dict(SuruID=SuruID, name=name, price=price, availability=availability, image=image)}")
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

			price_note = f"price {_fmt_price(price)}"
			if price is not None and price != old_price:
				price_note += f" (was {_fmt_price(old_price)})"
			stock = "in stock, last seen updated" if inStockStamp else f"not in stock ({str(availability or 'unknown').rsplit('/', 1)[-1]})"
			logger.info(f"{tag} Updated '{name or old_name}': {price_note}, {stock}")

		except Exception:
			# One bad page shouldn't stop the rest of the wishlist from updating.
			logger.exception(f"{tag} Error scraping {url}")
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
		logger.info(f"Scraper session impersonating {impersonate}")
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


def getSoup(url:str, tag:str=""):
	prefix = f"{tag} " if tag else ""
	_, timeout = _scraper_settings()
	headers = generate_headers(url)
	logger.debug(f"{prefix}GET {url} extra headers={headers}")
	started = time.monotonic()
	try:
		response = get_session().get(url, timeout=timeout, headers=headers)
	except cffi_requests.RequestsError as e:
		logger.error(f"{prefix}GET {url} failed after {time.monotonic() - started:.2f}s: {e}")
		return None

	elapsed = time.monotonic() - started
	size_kb = len(response.content) / 1024
	if response.status_code != 200:
		if _is_challenge(response):
			reason = f"blocked by Cloudflare challenge (HTTP {response.status_code})"
		elif response.status_code == 503:
			reason = "HTTP 503 (site down or under maintenance)"
		else:
			reason = f"HTTP {response.status_code}"
		logger.error(f"{prefix}GET {url} -> {reason} in {elapsed:.2f}s")
		save_response(response, url, reason, _scraper_settings()[0], headers)
		return None

	logger.info(f"{prefix}GET {url} -> HTTP 200 in {elapsed:.2f}s ({size_kb:.0f} KB)")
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
			logger.warning("Skipping an ld+json block that is not valid JSON")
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
	if product is None:
		logger.error("No JSON-LD Product block on the page (not a product page, or the site layout changed)")
		return None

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


# --- flask --app server debug-fetch URL --------------------------------------------------

@click.command('debug-fetch')
@click.argument('url')
def debug_fetch_command(url):
	"""Fetch one URL exactly as the scraper would, save the response, and print what came back."""
	impersonate, timeout = _scraper_settings()
	headers = generate_headers(url)
	click.echo(f"GET {url}\n  impersonate={impersonate} extra headers={headers}")
	try:
		response = get_session().get(url, timeout=timeout, headers=headers)
	except cffi_requests.RequestsError as e:
		raise click.ClickException(f"request failed: {e}")

	reason = "ok" if response.status_code == 200 else (
		"Cloudflare challenge" if _is_challenge(response) else f"HTTP {response.status_code}")
	path = save_response(response, url, reason, impersonate, headers, force=True)
	details = json.loads(path.read_text(encoding="utf-8")) if path else {}
	resp = details.get("response", {})

	click.echo(f"  -> HTTP {response.status_code} ({reason}), {resp.get('http_version')}, "
		f"{resp.get('bytes')} bytes in {resp.get('elapsed_seconds')}s from {resp.get('server_ip')}")
	for key, value in resp.get("key_headers", {}).items():
		click.echo(f"     {key}: {value}")
	if resp.get("cookies_set"):
		click.echo(f"     cookies set: {', '.join(resp['cookies_set'])}")
	if details.get("cloudflare"):
		click.echo(f"  Cloudflare page markers: {details['cloudflare']}")
	if response.status_code == 200:
		product = _find_product(BeautifulSoup(response.content, "lxml"))
		click.echo(f"  Product JSON-LD found: {'yes' if product else 'no'}")
	if path:
		click.echo(f"  saved: {path.with_suffix('.html')}\n         {path}")
