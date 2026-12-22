import pytest

from server import debug_capture


@pytest.fixture(autouse=True)
def no_debug_captures_in_repo(tmp_path_factory, monkeypatch):
    """Keep failed-response captures out of data/debug_responses during tests (disabled by default;
    tests that exercise capturing patch settings themselves)."""
    monkeypatch.setattr(debug_capture, "settings", lambda: (False, tmp_path_factory.mktemp("captures"), 50))
