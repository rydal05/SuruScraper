"""Parser tests for suruSchemaScrape. Run: .venv/bin/python -m pytest tests/test_scrape_schema.py

(Don't run bare `pytest tests/`: tests/test_main.py executes on import.)
"""
import json
from pathlib import Path

import pytest
from bs4 import BeautifulSoup

from server.scrape import suruSchemaScrape

FIXTURES = Path(__file__).resolve().parent / "fixtures"
JP_PAGE = FIXTURES / "jp_product_186036295.html"


def soup_from_ld(*blocks):
    scripts = "".join(
        f'<script type="application/ld+json">{json.dumps(block, ensure_ascii=False)}</script>'
        for block in blocks
    )
    return BeautifulSoup(f"<html><head>{scripts}</head><body></body></html>", "lxml")


def as_dict(result):
    keys = ("SuruID", "name", "price", "availability", "dateLastSeen", "description", "image")
    return dict(zip(keys, result))


BREADCRUMB = {"@context": "https://schema.org/", "@type": "BreadcrumbList", "itemListElement": []}


def test_jp_saved_page():
    soup = BeautifulSoup(JP_PAGE.read_text(encoding="utf-8"), "lxml")
    item = as_dict(suruSchemaScrape(soup))

    assert item["SuruID"] == "186036295"
    assert item["name"] == "HellSinker[第六版/パッケージ茶色] / RUMINANT’S WHIMPER"
    assert item["price"] == 2500
    assert item["availability"] == "https://schema.org/InStock"
    assert item["dateLastSeen"] is not None
    assert item["description"] == "メディア：プレスCD　OS：Windows98SE/2000/XP/Vista/7"
    assert item["image"] == "https://cdn.suruga-ya.jp/database/pics_webp/game/186036295.jpg.webp"


def test_en_shape_single_object_and_offer():
    # The shape the original EN parser was written against: one object, offers as a dict.
    product = {
        "@type": "Product",
        "productID": "2K2618",
        "name": "Some Figure",
        "description": "desc",
        "image": "https://example.test/2K2618.jpg",
        "offers": {"@type": "Offer", "price": 1200, "availability": "http://schema.org/InStock"},
    }
    item = as_dict(suruSchemaScrape(soup_from_ld(BREADCRUMB, product)))
    assert (item["SuruID"], item["name"], item["price"]) == ("2K2618", "Some Figure", 1200)
    assert item["dateLastSeen"] is not None


def test_jp_shape_out_of_stock_has_no_last_seen():
    product = {
        "@type": "Product",
        "productID": "ZHORE9659",
        "name": "Sold out",
        "offers": [{"@type": "Offer", "price": "3980", "availability": "https://schema.org/OutOfStock"}],
    }
    item = as_dict(suruSchemaScrape(soup_from_ld(BREADCRUMB, [product])))
    assert item["price"] == 3980
    assert item["availability"] == "https://schema.org/OutOfStock"
    assert item["dateLastSeen"] is None


def test_multiple_offers_prefers_cheapest_in_stock():
    product = {
        "@type": "Product",
        "productID": "1",
        "name": "x",
        "offers": [
            {"price": "500", "availability": "https://schema.org/OutOfStock"},
            {"price": "2,800", "availability": "https://schema.org/InStock"},
            {"price": "1800", "availability": "https://schema.org/InStock"},
        ],
    }
    item = as_dict(suruSchemaScrape(soup_from_ld([product])))
    assert item["price"] == 1800
    assert item["dateLastSeen"] is not None


@pytest.mark.parametrize("offers", [None, [], {}])
def test_missing_offers_do_not_crash(offers):
    item = as_dict(suruSchemaScrape(soup_from_ld([{"@type": "Product", "name": "x", "offers": offers}])))
    assert item["price"] is None and item["availability"] is None and item["dateLastSeen"] is None


def test_no_product_block_returns_none():
    assert suruSchemaScrape(soup_from_ld(BREADCRUMB)) is None
    assert suruSchemaScrape(BeautifulSoup('<script type="application/ld+json">{not json</script>', "lxml")) is None
