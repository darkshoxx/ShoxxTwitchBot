"""log.py: where the bot's messages go. Tried with the real function and a temporary folder."""
import io
import logging

import pytest

from shoxx_twitch_bot import log


@pytest.fixture
def clean_logging():
    """Leave the loggers as they were: handlers, the root's level and the package's level."""
    root, package = logging.getLogger(), logging.getLogger(log.PACKAGE)
    before = (root.level, package.level)
    yield
    log.remove_logging()
    root.setLevel(before[0])
    package.setLevel(before[1])


def set_up(tmp_path, level="INFO"):
    console = io.StringIO()
    log_file = tmp_path / "logs" / "bot.log"
    log.real_setup_logging(level=level, log_file=log_file, stream=console)
    return console, log_file


@pytest.mark.parametrize("setting, level, has_problem", [
    (None, "INFO", False),
    ("", "INFO", False),
    ("debug", "DEBUG", False),
    ("  Warning ", "WARNING", False),
    ("ERROR", "ERROR", False),
    ("chatty", "INFO", True),
])
def test_level_comes_from_the_setting(monkeypatch, setting, level, has_problem):
    if setting is None:
        monkeypatch.delenv("LOG_LEVEL", raising=False)
    else:
        monkeypatch.setenv("LOG_LEVEL", setting)
    name, problem = log.chosen_level()
    assert name == level
    assert (problem is not None) == has_problem


def test_messages_go_to_console_and_file(tmp_path, clean_logging):
    console, log_file = set_up(tmp_path)
    logging.getLogger("shoxx_twitch_bot.bot.main").info("Bot started")
    line = console.getvalue().strip()
    assert line.endswith("INFO    main: Bot started")
    assert len(line.split()[0]) == 8                       # the time, as 14:03:22
    written = log_file.read_text(encoding="utf-8").strip()
    assert written.endswith("INFO    main: Bot started")
    assert len(written.split()[0]) == 10                   # the date, as 2026-12-27


def test_detail_is_left_out_by_default(tmp_path, clean_logging):
    console, log_file = set_up(tmp_path)
    logger = logging.getLogger("shoxx_twitch_bot.bot.main")
    logger.debug("alice said hello")
    logger.warning("something odd")
    assert "alice said hello" not in console.getvalue()
    assert "something odd" in console.getvalue()
    assert "alice said hello" not in log_file.read_text(encoding="utf-8")


def test_debug_level_shows_the_detail(tmp_path, clean_logging):
    console, log_file = set_up(tmp_path, level="DEBUG")
    logging.getLogger("shoxx_twitch_bot.bot.main").debug("alice said hello")
    assert "DEBUG   main: alice said hello" in console.getvalue()
    assert "alice said hello" in log_file.read_text(encoding="utf-8")


def test_libraries_are_shown_from_warning(tmp_path, clean_logging):
    console, _ = set_up(tmp_path, level="DEBUG")
    library = logging.getLogger("some_library.client")
    library.info("chatter")
    library.warning("connection lost")
    assert "chatter" not in console.getvalue()
    assert "WARNING some_library.client: connection lost" in console.getvalue()


def test_an_error_is_written_with_its_place_in_the_code(tmp_path, clean_logging):
    console, log_file = set_up(tmp_path)
    try:
        raise RuntimeError("broken")
    except RuntimeError:
        logging.getLogger("shoxx_twitch_bot.bot.main").exception("check failed")
    written = log_file.read_text(encoding="utf-8")
    assert "ERROR   main: check failed" in written
    assert "Traceback" in written and "test_log.py" in written


def test_second_call_adds_nothing_and_sets_the_level(tmp_path, clean_logging):
    console, _ = set_up(tmp_path)
    handlers = list(logging.getLogger().handlers)
    log.real_setup_logging(level="DEBUG", log_file=tmp_path / "other.log", stream=io.StringIO())
    assert logging.getLogger().handlers == handlers
    logging.getLogger("shoxx_twitch_bot.bot.main").debug("now visible")
    assert console.getvalue().count("now visible") == 1


def test_unknown_level_is_reported_and_info_is_used(tmp_path, clean_logging):
    console, _ = set_up(tmp_path, level="chatty")
    assert logging.getLogger(log.PACKAGE).level == logging.INFO
    assert "LOG_LEVEL 'chatty' is not one of" in console.getvalue()


def test_no_file_is_wanted(tmp_path, clean_logging):
    console = io.StringIO()
    log.real_setup_logging(level="INFO", log_file=None, stream=console)
    logging.getLogger("shoxx_twitch_bot.bot.main").info("console only")
    assert "console only" in console.getvalue()
    assert list(tmp_path.iterdir()) == []


def test_a_log_folder_that_cannot_be_made_does_not_stop_the_bot(tmp_path, clean_logging):
    blocker = tmp_path / "logs"
    blocker.write_text("a file where the folder should be", encoding="utf-8")
    console = io.StringIO()
    log.real_setup_logging(level="INFO", log_file=blocker / "bot.log", stream=console)
    assert "WARNING shoxx_twitch_bot: No log file:" in console.getvalue()
    logging.getLogger("shoxx_twitch_bot.bot.main").info("still working")
    assert "still working" in console.getvalue()


def test_a_full_file_starts_a_new_one(tmp_path, clean_logging, monkeypatch):
    monkeypatch.setattr(log, "MAX_BYTES", 300)
    _, log_file = set_up(tmp_path)
    logger = logging.getLogger("shoxx_twitch_bot.bot.main")
    for number in range(20):
        logger.info(f"line number {number} with some text to fill the file")
    names = sorted(path.name for path in log_file.parent.iterdir())
    assert "bot.log" in names and "bot.log.1" in names
    assert len(names) <= log.KEPT_FILES + 1


def test_the_bot_package_sets_up_the_log_when_it_is_loaded():
    """bot/__init__.py calls setup_logging(); in the tests that name is the stand-in from conftest."""
    import shoxx_twitch_bot.bot as bot_package

    assert bot_package.setup_logging is log.setup_logging
    assert log.setup_logging is not log.real_setup_logging


def test_the_tests_write_no_log_file_into_the_repo():
    assert log._own_handlers(logging.getLogger()) == []
