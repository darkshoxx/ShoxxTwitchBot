"""Set-up shared by every test.

The tests follow the two halves of the package in src/shoxx_twitch_bot:

    tests/bot    the chat bot and its helpers  (shoxx_twitch_bot.bot)
    tests/tools  the offline tools             (shoxx_twitch_bot.tools)

Everything runs in the one environment `TwitchBot`. This file holds what both halves need:

1. `.env` is never loaded, so no real secret is in memory during a test. The bot's log
   set-up is switched off, so no log file is written.
2. A guard fails any test that tries to write a file inside the repo.
3. A guard fails any test that tries to reach the internet through urllib or requests.
4. The test categories (see `pytest_collection_modifyitems` at the bottom).
"""
import builtins
import io
import sys
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parent
REPO = TESTS.parent
# src/ is on the path so the tests also run before `pip install -e .`; the repo root is
# there for obs_script.py, and tests/ for support.py.
for _p in (REPO, REPO / "src", TESTS):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

# ── 1. Never load the real .env ───────────────────────────────────────────────
# The project's modules call load_dotenv() when they are imported. This runs before any
# of them is imported, so that call does nothing.
import dotenv  # noqa: E402

dotenv.load_dotenv = lambda *args, **kwargs: False

# ── 1b. No log file from the tests ────────────────────────────────────────────
# The bot package sets up its log when it is imported (console and logs/bot.log). In the
# tests that call does nothing; pytest collects the log records itself (fixture `caplog`).
# tests/test_log.py keeps the real function and tries it with a temporary folder.
import shoxx_twitch_bot.log as _log  # noqa: E402

_log.real_setup_logging = _log.setup_logging      # kept under this name for tests/test_log.py
_log.setup_logging = lambda *args, **kwargs: None
# Every level is on during the tests, so that each log line is really built and `caplog` sees it.
import logging  # noqa: E402

logging.getLogger(_log.PACKAGE).setLevel(logging.DEBUG)

_real_open = builtins.open
# Folders inside the repo that the test tools themselves write to.
_WRITE_ALLOWED = (".pytest_cache", "__pycache__", "htmlcov")


@pytest.fixture(autouse=True)
def no_outside_world(tmp_path, monkeypatch):
    """Runs around every test: no writes into the repo, no internet."""

    # ── 2. no writes into the repo ──
    def guarded_open(file, mode="r", *args, **kwargs):
        if isinstance(file, (str, Path)) and any(c in mode for c in "wax+"):
            target = Path(file).resolve()
            if REPO in target.parents and not any(part in _WRITE_ALLOWED for part in target.parts):
                raise AssertionError(f"a test tried to write into the repo: {target}")
        return _real_open(file, mode, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", guarded_open)
    monkeypatch.setattr(io, "open", guarded_open)   # pathlib's write_text / open go through io.open

    # ── 3. no internet ──
    import urllib.request

    def _no_urlopen(*args, **kwargs):
        raise AssertionError("a test tried to open a real URL")

    monkeypatch.setattr(urllib.request, "urlopen", _no_urlopen)

    try:
        import requests
    except ImportError:
        requests = None
    if requests is not None:
        def _no_requests(*args, **kwargs):
            raise AssertionError("a test tried to make a real HTTP request")

        monkeypatch.setattr(requests, "get", _no_requests)
        monkeypatch.setattr(requests, "post", _no_requests)


# ── 4. Test categories ────────────────────────────────────────────────────────
# Complexity: tests (or whole files) marked `integration`; every other test becomes `unit`.
# Severity:   tests marked `critical`; every other test becomes `less_critical`.
# Speed:      measured, not judged. Tests listed in tests/slow_tests.txt are `slow`,
#             every other test is `fast`.
# Known bugs: every test under a `known_bugs` folder gets the `known_bug` marker.
# Windows:    tests marked `windows` are skipped on every other system.
def pytest_collection_modifyitems(config, items):
    not_windows = pytest.mark.skip(reason="needs Windows") if sys.platform != "win32" else None
    slow_file = TESTS / "slow_tests.txt"
    slow = set()
    if slow_file.exists():
        slow = {line.strip() for line in slow_file.read_text(encoding="utf-8").splitlines()
                if line.strip() and not line.startswith("#")}
    for item in items:
        if not_windows and item.get_closest_marker("windows"):
            item.add_marker(not_windows)
        if not item.get_closest_marker("integration"):
            item.add_marker(pytest.mark.unit)
        if not item.get_closest_marker("critical"):
            item.add_marker(pytest.mark.less_critical)
        relative = Path(str(item.fspath)).resolve().relative_to(REPO).as_posix()
        test_id = relative + "::" + item.nodeid.split("::", 1)[1]
        item.add_marker(pytest.mark.slow if test_id in slow else pytest.mark.fast)
        if "known_bugs" in Path(str(item.fspath)).parts:
            item.add_marker(pytest.mark.known_bug)
