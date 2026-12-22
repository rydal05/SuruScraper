import logging
logger = logging.getLogger(__name__)
logger.info(f'Started in {__name__}')

import sqlite3

from flask import Blueprint, jsonify, request, session

from server.auth import INIT_DB_HINT, login_required
from server.db import add_item, delete_item, get_all_items, seed_db

bp = Blueprint('wishlist', __name__, url_prefix='/api')

DEFAULT_SETTINGS = {
    'notification': 'web',
    'scan_interval': 'hourly',
    'scan_time': 'XX:00',
    'theme': 'light',
}


def _settings():
    return {**DEFAULT_SETTINGS, **session.get('dashboard_settings', {})}


@bp.get('/items')
@login_required
def list_items():
    return jsonify(items=[dict(row) for row in get_all_items()])


@bp.post('/items')
@login_required
def create_item():
    data = request.get_json(silent=True) or {}
    url = (data.get('url') or '').strip()
    display_name = (data.get('name') or '').strip() or 'BLANK'

    if not url:
        return jsonify(error='A wishlist URL is required.'), 400

    try:
        added = add_item(url, display_name)
    except sqlite3.OperationalError:
        return jsonify(error=INIT_DB_HINT), 500

    if not added:
        return jsonify(error='That URL is already on the wishlist.'), 409

    return jsonify(message='Wishlist item added.'), 201


@bp.delete('/items/<int:item_id>')
@login_required
def remove_item(item_id):
    delete_item(item_id)
    return jsonify(message='Wishlist item removed.')


@bp.post('/scrape')
@login_required
def scrape_now():
    from server.scrape import suru_scrape_task

    try:
        started = suru_scrape_task()
    except sqlite3.OperationalError:
        return jsonify(error=INIT_DB_HINT), 500
    except Exception as exc:
        logger.exception('Manual scrape failed')
        return jsonify(error=f'Scrape failed: {exc}'), 500

    if started is False:
        return jsonify(error='A scrape is already running.'), 409
    return jsonify(message='Scrape started and completed for the current wishlist.')


@bp.get('/settings')
@login_required
def get_settings():
    return jsonify(settings=_settings())


@bp.put('/settings')
@login_required
def save_settings():
    data = request.get_json(silent=True) or {}
    session['dashboard_settings'] = {
        key: data.get(key, default) for key, default in DEFAULT_SETTINGS.items()
    }
    return jsonify(message='Settings saved for this session.', settings=_settings())


@bp.post('/settings/import-seed')
@login_required
def import_seed():
    try:
        seed_db()
    except sqlite3.OperationalError:
        return jsonify(error=INIT_DB_HINT), 500
    return jsonify(message='Seed links imported from data/seed.txt.')
