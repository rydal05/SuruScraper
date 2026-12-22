"""Logging setup for every entry point (python -m server.app, flask run, gunicorn).

Handlers go on the *root* logger so that every module's `logging.getLogger(__name__)` (and
werkzeug's request log, APScheduler's job log) reaches both the terminal and the log file.
Settings come from config.ini [logging]; the LOG_LEVEL and LOG_FILE environment variables
override them, e.g. `LOG_LEVEL=DEBUG python -m server.app`.
"""
import configparser
import logging
import os
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent

CONSOLE_FORMAT = '%(asctime)s %(levelname)-7s %(name)s: %(message)s'
FILE_FORMAT = '%(asctime)s %(levelname)-7s %(name)s [%(threadName)s]: %(message)s'
DATE_FORMAT = '%Y-%m-%d %H:%M:%S'

_configured = False


def _settings():
    config = configparser.ConfigParser()
    config.read(ROOT_DIR / 'config.ini')
    section = config['logging'] if config.has_section('logging') else {}

    level = os.environ.get('LOG_LEVEL') or section.get('level', 'INFO')
    log_file = Path(os.environ.get('LOG_FILE') or section.get('file', 'server.log'))
    if not log_file.is_absolute():
        log_file = ROOT_DIR / log_file  # not CWD-relative: always <repo>/server.log by default
    max_bytes = int(section.get('max_bytes', 1_000_000))
    backups = int(section.get('backups', 3))
    return level.upper(), log_file, max_bytes, backups


def configure_logging(force=False):
    """Idempotent; returns the log file path. Safe to call from create_app()."""
    global _configured
    level, log_file, max_bytes, backups = _settings()
    if _configured and not force:
        return log_file

    root = logging.getLogger()
    for handler in list(root.handlers):
        if getattr(handler, '_suruscraper', False):
            root.removeHandler(handler)
            handler.close()
    root.setLevel(level)

    console = logging.StreamHandler(sys.stderr)
    console.setFormatter(logging.Formatter(CONSOLE_FORMAT, DATE_FORMAT))

    log_file.parent.mkdir(parents=True, exist_ok=True)
    file_handler = RotatingFileHandler(log_file, maxBytes=max_bytes, backupCount=backups, encoding='utf-8')
    file_handler.setFormatter(logging.Formatter(FILE_FORMAT, DATE_FORMAT))

    for handler in (console, file_handler):
        handler._suruscraper = True
        root.addHandler(handler)

    # APScheduler's setup chatter ("Adding job tentatively...") adds nothing; job runs are logged by
    # apscheduler.executors and by server.scheduler / server.scrape.
    logging.getLogger('apscheduler.scheduler').setLevel(logging.WARNING)

    _configured = True
    logging.getLogger(__name__).info(f'Logging at {level} to terminal and {log_file}')
    return log_file
