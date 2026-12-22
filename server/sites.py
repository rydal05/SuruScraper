"""Which Suruga-ya storefront a product URL belongs to."""
from urllib.parse import urlparse

# host suffix -> site key. suruga-ya.com is the English/international store, suruga-ya.jp the Japanese one.
SITES = {
    'suruga-ya.com': 'com',
    'suruga-ya.jp': 'jp',
}

SITE_LABELS = {'com': 'suruga-ya.com', 'jp': 'suruga-ya.jp'}


def detect_site(url: str):
    """Return 'com' or 'jp' for a Suruga-ya URL, else None. A missing scheme is tolerated."""
    url = (url or '').strip()
    if not url:
        return None
    if '://' not in url:
        url = 'https://' + url

    try:
        host = (urlparse(url).hostname or '').lower()
    except ValueError:
        return None

    for domain, site in SITES.items():
        if host == domain or host.endswith('.' + domain):
            return site
    return None


def normalize_url(url: str):
    """Strip whitespace and add https:// when the scheme was left off."""
    url = (url or '').strip()
    return url if '://' in url else 'https://' + url
