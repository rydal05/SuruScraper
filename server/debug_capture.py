"""Save failed scraper responses to disk so blocks (e.g. Cloudflare's 403 challenge) can be inspected.

Each capture is two files in config.ini [scraper] debug_dir (default data/debug_responses/):
  <stamp>_<site>_<status>.html  the exact response body
  <stamp>_<site>_<status>.json  request/response details plus any Cloudflare challenge markers
Only the newest `keep_responses` captures are kept.
"""
import configparser
import json
import logging
import re
from datetime import datetime
from pathlib import Path

from server.sites import detect_site

logger = logging.getLogger(__name__)

ROOT_DIR = Path(__file__).resolve().parent.parent

# libcurl CURL_HTTP_VERSION_* values as reported by curl_cffi's response.http_version
HTTP_VERSIONS = {1: 'HTTP/1.0', 2: 'HTTP/1.1', 3: 'HTTP/2', 30: 'HTTP/3'}

# Response headers worth surfacing at a glance (all headers are saved anyway).
KEY_HEADERS = ('server', 'cf-ray', 'cf-mitigated', 'cf-cache-status', 'content-type', 'retry-after')


def settings():
    config = configparser.ConfigParser()
    config.read(ROOT_DIR / 'config.ini')
    section = config['scraper'] if config.has_section('scraper') else {}
    enabled = section.get('save_failed_responses', 'true').strip().lower() in ('1', 'true', 'yes', 'on')
    debug_dir = Path(section.get('debug_dir', 'data/debug_responses'))
    if not debug_dir.is_absolute():
        debug_dir = ROOT_DIR / debug_dir
    return enabled, debug_dir, int(section.get('keep_responses', 50))


def challenge_markers(html: str):
    """What a Cloudflare interstitial page says about itself. Empty dict if it isn't one."""
    head = html[:20000]
    markers = {}

    title = re.search(r'<title[^>]*>(.*?)</title>', head, re.S | re.I)
    if title:
        markers['title'] = title.group(1).strip()

    # window._cf_chl_opt = {... cType: 'managed', cRay: '...', ...}
    for key in ('cType', 'cRay', 'cZone', 'cH'):
        match = re.search(rf"\b{key}\s*:\s*'([^']*)'", head)
        if match:
            markers[key] = match.group(1) if key != 'cH' else f'{match.group(1)[:12]}…'

    signals = {
        'cf_chl_opt': '_cf_chl_opt' in head,
        'challenge_platform_script': '/cdn-cgi/challenge-platform/' in head,
        'turnstile_widget': 'challenges.cloudflare.com/turnstile' in head or 'cf-turnstile' in head,
        'mentions_javascript_and_cookies': 'Enable JavaScript and cookies' in head,
    }
    markers.update({name: True for name, present in signals.items() if present})
    return markers if any(k != 'title' for k in markers) else {}


def _response_details(response, url, reason, impersonate, request_headers):
    headers = {k.lower(): v for k, v in response.headers.items()}
    cookies = []
    try:
        cookies = sorted({cookie.name for cookie in response.cookies.jar})
    except AttributeError:
        cookies = sorted(response.cookies.keys()) if hasattr(response.cookies, 'keys') else []

    html = response.text
    return {
        'captured_at': datetime.now().isoformat(timespec='seconds'),
        'reason': reason,
        'request': {
            'url': url,
            'impersonate': impersonate,
            # Only the headers SuruScraper adds; curl_cffi supplies the rest of Chrome's headers itself.
            'extra_headers': request_headers,
        },
        'response': {
            'status': response.status_code,
            'reason': getattr(response, 'reason', None),
            'final_url': str(response.url),
            'http_version': HTTP_VERSIONS.get(getattr(response, 'http_version', None), getattr(response, 'http_version', None)),
            'elapsed_seconds': round(response.elapsed.total_seconds(), 3) if getattr(response, 'elapsed', None) else None,
            'server_ip': getattr(response, 'primary_ip', None),
            'redirects': [str(r.url) for r in (getattr(response, 'history', None) or [])],
            'bytes': len(response.content),
            'key_headers': {k: headers[k] for k in KEY_HEADERS if k in headers},
            'cookies_set': cookies,
            'headers': headers,
        },
        'cloudflare': challenge_markers(html),
    }


def _prune(debug_dir: Path, keep: int):
    captures = sorted(debug_dir.glob('*.json'))
    for old in captures[:max(len(captures) - keep, 0)]:
        old.unlink(missing_ok=True)
        old.with_suffix('.html').unlink(missing_ok=True)


def save_response(response, url, reason, impersonate='', request_headers=None, force=False):
    """Write the response body and details; returns the .json path, or None if disabled/failed."""
    enabled, debug_dir, keep = settings()
    if not (enabled or force):
        return None

    try:
        details = _response_details(response, url, reason, impersonate, request_headers or {})
        debug_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime('%Y%m%d-%H%M%S-%f')
        base = debug_dir / f'{stamp}_{detect_site(url) or "other"}_{response.status_code}'
        base.with_suffix('.html').write_bytes(response.content)
        base.with_suffix('.json').write_text(json.dumps(details, indent=2, ensure_ascii=False), encoding='utf-8')
        _prune(debug_dir, keep)
    except Exception:
        logger.exception(f'Could not save debug capture for {url}')
        return None

    summary = ', '.join(f'{k}={v}' for k, v in details['cloudflare'].items() if k in ('cType', 'cRay', 'title'))
    logger.warning(f'Saved failed response to {base}.html/.json' + (f' ({summary})' if summary else ''))
    return base.with_suffix('.json')
