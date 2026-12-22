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
            'SELECT id, url, name, price, availability, dateLastSeen, timeLastSeen, lastChecked, cleaned '
            'FROM wishlist ORDER BY id DESC'
        ).fetchall()
    except sqlite3.OperationalError:
        return []


def get_item_by_id(item_id: int):
    try:
        return dict(get_db().execute(
            'SELECT id, url, name, price, availability, dateLastSeen, timeLastSeen, lastChecked, cleaned '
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

def update_item(id: int, SuruID=None, name=None, price=None, availability=None,
                dateLastSeen=None, timeLastSeen=None, lastChecked=None):
    """Write the non-None fields to a wishlist row (None means "leave as is")."""
    updates = {
        'SuruID': SuruID,
        'name': name,
        'price': price,
        'availability': availability,
        'dateLastSeen': dateLastSeen,
        'timeLastSeen': timeLastSeen,
        'lastChecked': lastChecked,
    }
    updates = {column: value for column, value in updates.items() if value is not None}
    if not updates:
        return

    db = get_db()
    db.execute(
        f'UPDATE wishlist SET {", ".join(f"{column} = ?" for column in updates)} WHERE id = ?',
        [*updates.values(), id],
    )
    db.commit()


def add_price_history(wishlist_id: int, SuruID, price, availability, seen_datetime: str):
    db = get_db()
    db.execute(
        'INSERT INTO history_wishlist (SuruID, wishlist_id, price, availability, seen_datetime) '
        'VALUES (?, ?, ?, ?, ?)',
        (SuruID or 'N/A', wishlist_id, str(price), availability, seen_datetime),
    )
    db.commit()


def isCleaned(item_id: str):
    dbItem = get_item_by_id(item_id)

    if dbItem:
        return dbItem.get('cleaned')
    return None


def delete_item(item_id: int):
    db = get_db()
    db.execute('DELETE FROM history_wishlist WHERE wishlist_id = ?', (item_id,))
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


# Columns added after the first schema version: (table, column, definition).
# migrate_db() adds any that an existing database is missing, so upgrading doesn't need init-db
# (which would wipe the wishlist).
ADDED_COLUMNS = [
    ('wishlist', 'availability', 'TEXT'),
    ('wishlist', 'lastChecked', 'TEXT'),
    ('history_wishlist', 'availability', 'TEXT'),
]


def migrate_db():
    db = get_db()
    for table, column, definition in ADDED_COLUMNS:
        existing = {row['name'] for row in db.execute(f'PRAGMA table_info({table})')}
        if existing and column not in existing:  # empty set: table not created yet (pre init-db)
            db.execute(f'ALTER TABLE {table} ADD COLUMN {column} {definition}')
            logger.info(f'Added column {table}.{column}')
    db.commit()


def init_app(app):
    app.teardown_appcontext(close_db)
    app.cli.add_command(init_db_command)

    with app.app_context():
        try:
            migrate_db()
        except sqlite3.Error as e:
            logger.error(f'Database migration failed: {e}')