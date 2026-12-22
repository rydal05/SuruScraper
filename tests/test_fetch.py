"""Fetch-layer tests (no network). Run: .venv/bin/python -m pytest tests/test_fetch.py"""
from types import SimpleNamespace
from unittest import mock

import pytest

from server import scrape
from server.headers_generator import generate_headers

JP_URL = "https://www.suruga-ya.jp/product/detail/186036295"
COM_URL = "https://www.suruga-ya.com/en/product/2K2618"


def response(status=200, text="", headers=None):
    return SimpleNamespace(status_code=status, text=text, content=text.encode(), headers=headers or {})


@pytest.fixture(autouse=True)
def fresh_session():
    scrape._session = None
    yield
    scrape._session = None


def fake_session(result):
    session = mock.Mock()
    if isinstance(result, Exception):
        session.get.side_effect = result
    else:
        session.get.return_value = result
    scrape._session = session
    return session


def test_headers_only_add_language_per_site():
    # Everything else (User-Agent, sec-ch-ua, Accept...) must come from the impersonated Chrome.
    assert generate_headers(JP_URL) == {"Accept-Language": "ja,en-US;q=0.9,en;q=0.8"}
    assert generate_headers(COM_URL) == {"Accept-Language": "en-US,en;q=0.9"}
    assert generate_headers("") == {"Accept-Language": "en-US,en;q=0.9"}


def test_session_impersonates_configured_browser_and_is_reused():
    with mock.patch.object(scrape, "_scraper_settings", return_value=("chrome154", 15.0)), \
            mock.patch.object(scrape.cffi_requests, "Session") as Session:
        first = scrape.get_session()
        assert scrape.get_session() is first
    Session.assert_called_once_with(impersonate="chrome154")


def test_default_settings_impersonate_chrome(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)  # no config.ini here
    assert scrape._scraper_settings() == ("chrome", 15.0)
    (tmp_path / "config.ini").write_text("[scraper]\nimpersonate = chrome154\ntimeout = 5\n")
    assert scrape._scraper_settings() == ("chrome154", 5.0)


def test_get_soup_parses_ok_page_with_site_headers():
    session = fake_session(response(200, "<html><title>ok</title></html>"))
    soup = scrape.getSoup(JP_URL)
    assert soup.title.string == "ok"
    _, kwargs = session.get.call_args
    assert kwargs["headers"] == generate_headers(JP_URL)


@pytest.mark.parametrize("resp", [
    response(403, "<title>Just a moment...</title>"),
    response(403, "", {"cf-mitigated": "challenge"}),
    response(503, "<title>Site Under Maintenance</title>"),
    response(404, "not found"),
])
def test_get_soup_returns_none_for_blocked_or_error_pages(resp, caplog):
    fake_session(resp)
    assert scrape.getSoup(JP_URL) is None
    assert ("Cloudflare challenge" in caplog.text) == ("Just a moment" in resp.text or "cf-mitigated" in resp.headers)


def test_get_soup_returns_none_on_request_error():
    fake_session(scrape.cffi_requests.RequestsError("timed out"))
    assert scrape.getSoup(JP_URL) is None


def test_reset_session_closes_it():
    session = fake_session(response())
    scrape.reset_session()
    session.close.assert_called_once()
    assert scrape._session is None
