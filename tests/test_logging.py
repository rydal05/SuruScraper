"""Run: .venv/bin/python -m pytest tests/test_logging.py"""
import logging

import pytest

import importlib

# Not `from server import logger`: that name is the logging.Logger defined in server/__init__.py.
log_setup = importlib.import_module("server.logger")


@pytest.fixture
def isolated_root(monkeypatch, tmp_path):
    root = logging.getLogger()
    saved_handlers, saved_level = root.handlers[:], root.level
    monkeypatch.setattr(log_setup, "_configured", False)
    monkeypatch.setenv("LOG_FILE", str(tmp_path / "test.log"))
    monkeypatch.delenv("LOG_LEVEL", raising=False)
    yield tmp_path / "test.log"
    for handler in root.handlers[:]:
        if handler not in saved_handlers:
            root.removeHandler(handler)
            handler.close()
    root.setLevel(saved_level)


def ours():
    return [h for h in logging.getLogger().handlers if getattr(h, "_suruscraper", False)]


def test_module_loggers_reach_the_log_file(isolated_root):
    assert log_setup.configure_logging() == isolated_root
    logging.getLogger("server.scrape").info("hello from scrape")
    logging.getLogger("server.db").error("db problem")
    for handler in ours():
        handler.flush()
    text = isolated_root.read_text(encoding="utf-8")
    assert "INFO    server.scrape [MainThread]: hello from scrape" in text
    assert "ERROR   server.db [MainThread]: db problem" in text


def test_configure_is_idempotent(isolated_root):
    log_setup.configure_logging()
    log_setup.configure_logging()
    assert len(ours()) == 2  # one console, one file


def test_log_level_env_override(isolated_root, monkeypatch):
    monkeypatch.setenv("LOG_LEVEL", "debug")
    log_setup.configure_logging()
    assert logging.getLogger().level == logging.DEBUG


def test_test_apps_do_not_configure_logging(isolated_root, tmp_path):
    from server import create_app
    create_app({"TESTING": True, "DATABASE": str(tmp_path / "t.db")})
    assert ours() == []
