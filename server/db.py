import logging
logger = logging.getLogger(__name__)
logger.info(f'Started in {__name__}')

import sqlite3
from datetime import datetime

import click
from flask import current_app, g

from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
seed_path = BASE_DIR.parent/"data"/"seed.txt"
schema_file = BASE_DIR/"schema.sql"

def get_db():
    if 'db' not in g:
        g.db = sqlite3.connect(
            current_app.config['DATABASE'],
            detect_types=sqlite3.PARSE_DECLTYPES,
        )
        g.db.row_factory = sqlite3.Row

    return g.db


def close_db(e=None):
    db = g.pop('db', None)

    if db is not None:
        db.close()


def has_users():
    try:
        return get_db().execute('SELECT 1 FROM user LIMIT 1').fetchone() is not None
    except sqlite3.OperationalError:
        return False


def get_all_items():
    try:
        return get_db().execute(
            'SELECT id, url, name, price, dateLastSeen, timeLastSeen, cleaned '
            'FROM wishlist ORDER BY id DESC'
        ).fetchall()
    except sqlite3.OperationalError:
        return []


def get_item_by_id(item_id: int):
    try:
        return dict(get_db().execute(
            'SELECT id, url, name, price, dateLastSeen, timeLastSeen, cleaned '
            'FROM wishlist WHERE id = ?',
            (item_id,)
        ).fetchone())
    except sqlite3.OperationalError:
        return None


def insert_wishlist(url: str):
    db = get_db()
    db.execute(
        "INSERT OR IGNORE INTO wishlist (url, name) VALUES (?, 'BLANK')",
        (url,),
    )
    db.commit()
    return True


def pop_wishlist():
    return None


def add_item(url, name=None):
    """Insert a wishlist row; returns False if the URL is already tracked."""
    # Leave the other columns to their schema defaults: they're NOT NULL, and
    # INSERT OR IGNORE would silently drop a row that tried to set them to NULL.
    # Without a name the row gets the schema default ("N/A") until the scraper fills it in.
    db = get_db()
    if name is None:
        cursor = db.execute('INSERT OR IGNORE INTO wishlist (url) VALUES (?)', (url,))
    else:
        cursor = db.execute(
            'INSERT OR IGNORE INTO wishlist (url, name) VALUES (?, ?)',
            (url, name),
        )
    db.commit()
    return cursor.rowcount == 1

def update_item(id: int,SuruID: str, name=None, price=None, availability=None, dateLastSeen=None, description=None,image=None, timeLastSeen=None):
    fields = []
    values = []

    if SuruID is not None:
        fields.append('SuruID = ?')
        values.append(SuruID)

    if name is not None:
        fields.append('name = ?')
        values.append(name)

    if price is not None:
        fields.append('price = ?')
        values.append(price)

    if dateLastSeen is not None:
        fields.append('dateLastSeen = ?')
        values.append(dateLastSeen)

    if timeLastSeen is not None:
        fields.append('timeLastSeen = ?')
        values.append(timeLastSeen)

    if not fields:
        return

    values.append(id)

    db = get_db()
    cursor = db.cursor()

    cursor.execute(
        f'UPDATE wishlist SET {", ".join(fields)} WHERE id = ?',
        values,
    )

    db.commit()


def isCleaned(item_id: str):
    dbItem = get_item_by_id(item_id)

    if dbItem:
        return dbItem.get('cleaned')
    return None


def delete_item(item_id: int):
    db = get_db()
    db.execute('DELETE FROM wishlist WHERE id = ?', (item_id,))
    db.commit()

sqlite3.register_converter(
    'timestamp', lambda v: datetime.fromisoformat(v.decode())
)


def init_db():
    db = get_db()
    cursor = db.cursor() 

    with open(schema_file, 'r') as f:
        schema_sql = f.read().strip()

    try:
        for statement in schema_sql.split(';'):
            stripped_statement = statement.strip()
            if stripped_statement:
                cursor.execute(stripped_statement)

        seed_db()
        db.commit()
    except sqlite3.Error as e:
        logging.error(f'Error occurred: {e}')
        db.rollback()

    finally:
        db.close()

def seed_db():
    db = get_db()
    cursor = db.cursor()
    pages = []

    if not Path(seed_path).exists():
        logging.error("seed DNE")
        return
    
    with open(seed_path, 'r') as file:
        for line in file:
            cleaned_line = line.strip()
            if not cleaned_line:
                continue
            pages.append((cleaned_line,))
            logging.info(f"Found: {cleaned_line}")

    try:
        cursor.executemany("INSERT OR IGNORE INTO wishlist (url) VALUES (?)", pages)
        db.commit()
    except sqlite3.Error as e:
        logging.error(f'Error occurred while seeding: {e}')
        # db.rollback()

@click.command('init-db')
def init_db_command():
    """Clear the existing data and create new tables."""
    init_db()
    click.echo('Initialized the database.')


sqlite3.register_converter(
    "timestamp", lambda v: datetime.fromisoformat(v.decode())
)


def init_app(app):
    app.teardown_appcontext(close_db)
    app.cli.add_command(init_db_command)