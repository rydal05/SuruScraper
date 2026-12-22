"""Run: .venv/bin/python -m pytest tests/test_debug_capture.py"""
import json
from datetime import timedelta
from types import SimpleNamespace
from unittest import mock

import pytest

from server import debug_capture, scrape

JP_URL = "https://www.suruga-ya.jp/product/detail/186036295"

CHALLENGE = """<!DOCTYPE html><html><head><title>Just a moment...</title></head><body>
<p>Enable JavaScript and cookies to continue</p>
<script>(function(){window._cf_chl_opt = {cvId: '3',cZone: 'www.suruga-ya.jp',cType: 'managed',
cRay: 'abc123',cH: 'ChhUx7-SvqItyyt3zJEDG2JVvkw'};var a = document.createElement('script');
a.src = '/cdn-cgi/challenge-platform/h/g/orchestrate/chl_page/v1?ray=abc123';}());</script></body></html>"""


class FakeCookies:
    jar = [SimpleNamespace(name="__cf_bm")]


def fake_response(status=403, text=CHALLENGE, headers=None):
    return SimpleNamespace(
        status_code=status, text=text, content=text.encode(), reason="Forbidden", url=JP_URL,
        http_version=3, elapsed=timedelta(seconds=0.25), primary_ip="104.16.0.1", history=[],
        cookies=FakeCookies(),
        headers=headers if headers is not None else {"Server": "cloudflare", "CF-RAY": "abc123-NRT", "cf-mitigated": "challenge"},
    )


@pytest.fixture
def capture_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(debug_capture, "settings", lambda: (True, tmp_path, 3))
    return tmp_path


def test_challenge_markers_identify_a_managed_challenge():
    markers = debug_capture.challenge_markers(CHALLENGE)
    assert markers["cType"] == "managed" and markers["cRay"] == "abc123" and markers["cZone"] == "www.suruga-ya.jp"
    assert markers["challenge_platform_script"] and markers["cf_chl_opt"]
    assert markers["cH"].endswith("…") and len(markers["cH"]) == 13  # token truncated


def test_challenge_markers_empty_for_ordinary_pages():
    assert debug_capture.challenge_markers("<html><title>Site Under Maintenance</title></html>") == {}


def test_save_response_writes_body_and_details(capture_dir):
    path = debug_capture.save_response(fake_response(), JP_URL, "Cloudflare challenge", "chrome", {"Accept-Language": "ja"})
    assert path.parent == capture_dir and path.name.endswith("_jp_403.json")
    assert path.with_suffix(".html").read_text(encoding="utf-8") == CHALLENGE

    details = json.loads(path.read_text(encoding="utf-8"))
    assert details["request"] == {"url": JP_URL, "impersonate": "chrome", "extra_headers": {"Accept-Language": "ja"}}
    assert details["response"]["http_version"] == "HTTP/2"
    assert details["response"]["key_headers"] == {"server": "cloudflare", "cf-ray": "abc123-NRT", "cf-mitigated": "challenge"}
    assert details["response"]["cookies_set"] == ["__cf_bm"]
    assert details["cloudflare"]["cType"] == "managed"


def test_only_newest_captures_are_kept(capture_dir):
    for _ in range(5):
        debug_capture.save_response(fake_response(), JP_URL, "x")
    assert len(list(capture_dir.glob("*.json"))) == 3
    assert len(list(capture_dir.glob("*.html"))) == 3


def test_disabled_unless_forced(tmp_path, monkeypatch):
    monkeypatch.setattr(debug_capture, "settings", lambda: (False, tmp_path, 3))
    assert debug_capture.save_response(fake_response(), JP_URL, "x") is None
    assert list(tmp_path.iterdir()) == []
    assert debug_capture.save_response(fake_response(), JP_URL, "x", force=True) is not None


def test_get_soup_saves_blocked_responses(capture_dir):
    scrape._session = mock.Mock(**{"get.return_value": fake_response()})
    try:
        assert scrape.getSoup(JP_URL, "[1/1]") is None
    finally:
        scrape._session = None
    saved = json.loads(next(capture_dir.glob("*.json")).read_text(encoding="utf-8"))
    assert saved["reason"] == "blocked by Cloudflare challenge (HTTP 403)"
    assert saved["request"]["extra_headers"] == {"Accept-Language": "ja,en-US;q=0.9,en;q=0.8"}
