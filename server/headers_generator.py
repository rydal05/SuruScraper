import logging
logger = logging.getLogger(__name__)
logger.info(f'Started in {__name__}')

from server.sites import detect_site

# curl_cffi's Chrome impersonation already sends Chrome's own User-Agent, sec-ch-ua*, Accept,
# Accept-Encoding and sec-fetch-* headers, in Chrome's order, matching its TLS/HTTP2 fingerprint.
# Overriding those (e.g. with a random Firefox/Safari User-Agent) would contradict the fingerprint,
# which is itself a bot signal. So only add what a real visitor's browser would differ on: language.
ACCEPT_LANGUAGE = {
    'jp': 'ja,en-US;q=0.9,en;q=0.8',
    'com': 'en-US,en;q=0.9',
}


def generate_headers(url: str = ''):
    """Extra request headers for a product URL, layered on top of the impersonated browser's."""
    return {'Accept-Language': ACCEPT_LANGUAGE.get(detect_site(url), ACCEPT_LANGUAGE['com'])}
