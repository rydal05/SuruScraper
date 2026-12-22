"""Run: .venv/bin/python -m pytest tests/test_sites.py"""
import pytest

from server.sites import detect_site, normalize_url


@pytest.mark.parametrize("url, site", [
    ("https://www.suruga-ya.com/en/product/2K2618", "com"),
    ("https://suruga-ya.com/en/product/2K2618", "com"),
    ("https://www.suruga-ya.jp/product/detail/186036295", "jp"),
    ("http://www.suruga-ya.jp/product/detail/ZHORE9659?tenpo_cd=", "jp"),
    ("www.suruga-ya.jp/product/detail/186036295", "jp"),
    ("  HTTPS://WWW.SURUGA-YA.COM/en/product/X  ", "com"),
])
def test_detects_suruga_ya_sites(url, site):
    assert detect_site(url) == site


@pytest.mark.parametrize("url", [
    "", "   ", "not a url", "https://example.com/product/1",
    "https://suruga-ya.com.evil.test/x", "https://notsuruga-ya.jp/x",
])
def test_rejects_other_hosts(url):
    assert detect_site(url) is None


def test_normalize_url_adds_scheme():
    assert normalize_url(" www.suruga-ya.jp/product/detail/1 ") == "https://www.suruga-ya.jp/product/detail/1"
    assert normalize_url("http://www.suruga-ya.com/x") == "http://www.suruga-ya.com/x"
