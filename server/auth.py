import functools
import secrets
import sqlite3

from flask import Blueprint, g, jsonify, request, session
from werkzeug.security import check_password_hash, generate_password_hash

from server.db import get_db, has_users

bp = Blueprint('auth', __name__, url_prefix='/api/auth')

INIT_DB_HINT = 'Initialize the database first with `flask --app server init-db`.'


def _error(message, status=400):
    return jsonify(error=message), status


def _credentials():
    data = request.get_json(silent=True) or {}
    return (data.get('username') or '').strip(), data.get('password') or ''


def _public_user(user):
    return None if user is None else {'id': user['id'], 'username': user['username']}


@bp.get('/session')
def current_session():
    return jsonify(account_exists=g.account_exists, user=_public_user(g.user))


@bp.post('/register')
def register():
    username, password = _credentials()

    if has_users():
        return _error('An account already exists. Log in instead.', 409)
    if not username:
        return _error('Username is required.')
    if not password:
        return _error('Password is required.')

    db = get_db()
    try:
        db.execute(
            'INSERT INTO user (username, password) VALUES (?, ?)',
            (username, generate_password_hash(password)),
        )
        db.commit()
    except sqlite3.OperationalError:
        return _error(INIT_DB_HINT, 500)
    except sqlite3.IntegrityError:
        return _error(f'User {username} is already registered.', 409)

    return jsonify(message='Account created. Log in to continue.'), 201


@bp.post('/login')
def login():
    if not has_users():
        return _error('No account exists yet. Create one first.', 409)

    username, password = _credentials()
    user = get_db().execute(
        'SELECT * FROM user WHERE username = ?', (username,)
    ).fetchone()

    if user is None:
        return _error('Incorrect username.', 401)
    if not check_password_hash(user['password'], password):
        return _error('Incorrect password.', 401)

    session.clear()
    session['user_id'] = user['id']
    return jsonify(user=_public_user(user))


@bp.post('/forgot-password')
def forgot_password():
    if not has_users():
        return _error('No account exists yet. Create one first.', 409)

    username, _ = _credentials()
    if not username:
        return _error('Username is required.')

    db = get_db()
    user = db.execute('SELECT id FROM user WHERE username = ?', (username,)).fetchone()
    if user is None:
        return _error('No account matches that username.', 404)

    temporary_password = secrets.token_urlsafe(8)
    db.execute(
        'UPDATE user SET password = ? WHERE id = ?',
        (generate_password_hash(temporary_password), user['id']),
    )
    db.commit()
    return jsonify(message=f'Temporary password generated for {username}: {temporary_password}')


@bp.post('/logout')
def logout():
    session.clear()
    return jsonify(message='Logged out.')


@bp.before_app_request
def load_logged_in_user():
    g.account_exists = has_users()
    user_id = session.get('user_id')

    if user_id is None:
        g.user = None
    else:
        try:
            g.user = get_db().execute(
                'SELECT * FROM user WHERE id = ?', (user_id,)
            ).fetchone()
        except sqlite3.OperationalError:
            g.user = None


def login_required(view):
    @functools.wraps(view)
    def wrapped_view(**kwargs):
        if g.user is None:
            return _error('Log in required.', 401)
        return view(**kwargs)

    return wrapped_view
