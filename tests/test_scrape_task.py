"""End-to-end scrape task tests (no network). Run: .venv/bin/python -m pytest tests/test_scrape_task.py"""
import sqlite3
from pathlib import Path
from unittest import mock

import pytest
from bs4 import BeautifulSoup

from server import create_app, db
from server.scrape import suru_scrape_task

JP_PAGE = Path(__file__).resolve().parent / "fixtures" / "jp_product_186036295.html"
JP_URL = "https://www.suruga-ya.jp/product/detail/186036295"
OTHER_URL = "https://www.suruga-ya.com/en/product/2K2618"


def page(html):
    return BeautifulSoup(html, "lxml")


def jp_page(in_stock=True):
    html = JP_PAGE.read_text(encoding="utf-8")
    if not in_stock:
        html = html.replace("https://schema.org/InStock", "https://schema.org/OutOfStock").replace('"price":"2500"', '"price":"2700"')
    return page(html)


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setattr("server.db.seed_path", tmp_path / "no-seed.txt")  # start with an empty wishlist
    app = create_app({"TESTING": True, "DATABASE": str(tmp_path / "t.db")})
    with app.app_context():
        db.init_db()
    return app


def run_scrape(app, pages):
    """pages: url -> soup (or None for a failed fetch)."""
    with app.app_context(), mock.patch("server.scrape.time.sleep"), \
            mock.patch("server.scrape.getSoup", side_effect=lambda url, *_: pages[url]):
        return suru_scrape_task()


def row(app, url):
    with app.app_context():
        return dict(db.get_db().execute("SELECT * FROM wishlist WHERE url = ?", (url,)).fetchone())


def history(app):
    with app.app_context():
        return [dict(r) for r in db.get_db().execute("SELECT * FROM history_wishlist ORDER BY id")]


def add(app, *urls):
    with app.app_context():
        for url in urls:
            db.add_item(url)


def test_in_stock_scrape_fills_price_and_last_seen(app):
    add(app, JP_URL)
    before = row(app, JP_URL)
    assert before["price"] is None and before["dateLastSeen"] == "N/A" and before["lastChecked"] is None

    assert run_scrape(app, {JP_URL: jp_page()}) == {"total": 1, "updated": 1, "failed": 0}

    item = row(app, JP_URL)
    assert item["price"] == 2500
    assert item["availability"] == "https://schema.org/InStock"
    assert item["dateLastSeen"].count("/") == 2 and ":" not in item["dateLastSeen"]
    assert item["timeLastSeen"].count(":") == 1
    assert item["lastChecked"] == f'{item["dateLastSeen"]} {item["timeLastSeen"]}'
    assert [(h["price"], h["SuruID"]) for h in history(app)] == [("2500", "186036295")]


def test_out_of_stock_updates_price_but_keeps_last_seen(app):
    add(app, JP_URL)
    run_scrape(app, {JP_URL: jp_page()})
    seen = row(app, JP_URL)

    with mock.patch("server.scrape.datetime") as fake_dt:
        fake_dt.now.return_value.strftime.side_effect = lambda fmt: {"%m/%d/%Y %H:%M": "01/01/2030 09:00"}.get(fmt, "X")
        run_scrape(app, {JP_URL: jp_page(in_stock=False)})

    item = row(app, JP_URL)
    assert item["price"] == 2700
    assert item["availability"] == "https://schema.org/OutOfStock"
    assert (item["dateLastSeen"], item["timeLastSeen"]) == (seen["dateLastSeen"], seen["timeLastSeen"])
    assert item["lastChecked"] == "01/01/2030 09:00"
    assert [h["price"] for h in history(app)] == ["2500", "2700"]


def test_failed_fetch_is_counted_and_does_not_stop_the_rest(app):
    add(app, OTHER_URL, JP_URL)
    result = run_scrape(app, {OTHER_URL: None, JP_URL: jp_page()})
    assert result == {"total": 2, "updated": 1, "failed": 1}
    assert row(app, JP_URL)["price"] == 2500
    assert row(app, OTHER_URL)["price"] is None


def test_exception_on_one_item_does_not_stop_the_rest(app):
    add(app, OTHER_URL, JP_URL)

    def fetch(url, *_):
        if url == OTHER_URL:
            raise TimeoutError("boom")
        return jp_page()

    with app.app_context(), mock.patch("server.scrape.time.sleep"), mock.patch("server.scrape.getSoup", side_effect=fetch):
        assert suru_scrape_task() == {"total": 2, "updated": 1, "failed": 1}
    assert row(app, JP_URL)["price"] == 2500


def test_scrape_endpoint_reports_counts(app):
    add(app, OTHER_URL, JP_URL)
    client = app.test_client()
    client.post("/api/auth/register", json={"username": "me", "password": "pw"})
    client.post("/api/auth/login", json={"username": "me", "password": "pw"})
    with mock.patch("server.scrape.time.sleep"), \
            mock.patch("server.scrape.getSoup", side_effect=lambda url, *_: jp_page() if url == JP_URL else None):
        response = client.post("/api/scrape")
    assert response.status_code == 200
    assert response.get_json()["message"].startswith("Scrape finished: updated 1 of 2 items. 1 could not be read")
    items = {i["url"]: i for i in client.get("/api/items").get_json()["items"]}
    assert items[JP_URL]["price"] == 2500 and items[JP_URL]["timeLastSeen"] != "N/A"


def test_migration_adds_columns_to_an_existing_database(tmp_path):
    path = tmp_path / "old.db"
    con = sqlite3.connect(path)
    con.executescript("""
        CREATE TABLE user (id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT UNIQUE NOT NULL, password TEXT NOT NULL);
        CREATE TABLE wishlist (id INTEGER PRIMARY KEY AUTOINCREMENT, SuruID TEXT NOT NULL DEFAULT "N/A",
            url TEXT UNIQUE NOT NULL, name TEXT NOT NULL DEFAULT "N/A", price INTEGER NOT NULL DEFAULT 0,
            dateLastSeen TEXT NOT NULL DEFAULT "N/A", timeLastSeen TEXT NOT NULL DEFAULT "N/A",
            cleaned BOOLEAN NOT NULL DEFAULT 0, visible BOOLEAN NOT NULL DEFAULT 1);
        CREATE TABLE history_wishlist (id INTEGER PRIMARY KEY AUTOINCREMENT, SuruID TEXT NOT NULL,
            wishlist_id INTEGER NOT NULL, price TEXT NOT NULL, seen_datetime TEXT NOT NULL);
        INSERT INTO wishlist (url) VALUES ('https://www.suruga-ya.jp/product/detail/186036295');
    """)
    con.close()

    app = create_app({"TESTING": True, "DATABASE": str(path)})
    assert row(app, JP_URL)["lastChecked"] is None  # columns exist, data kept
    run_scrape(app, {JP_URL: jp_page()})
    assert row(app, JP_URL)["price"] == 2500
    assert history(app)[0]["availability"] == "https://schema.org/InStock"
