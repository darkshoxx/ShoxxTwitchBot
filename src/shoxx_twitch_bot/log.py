"""The bot's log: where its messages go and how they look.

Every file of the bot has its own logger:

    import logging
    logger = logging.getLogger(__name__)
    logger.info("Bot started")

and setup_logging(), called once when the bot package is loaded (bot/__init__.py), sends
the messages to two places:

  the console   as before: in OBS that is the script log window.  14:03:22 INFO    main: Bot started
  logs/bot.log  with the date. A new file starts at 1 MB; the last five are kept.

Levels:
  ERROR    something failed and a feature did not work
  WARNING  unexpected, but handled
  INFO     what the bot did
  DEBUG    detail for finding a fault, for example every chat message and every check on it

Shown are INFO and above. The setting LOG_LEVEL in .env changes that (DEBUG, INFO, WARNING, ERROR).
Messages of the libraries (twitchAPI, aiohttp, ...) are shown from WARNING.
"""
import logging
import logging.handlers
import os
import sys

from shoxx_twitch_bot.paths import REPO_ROOT    # importing paths also loads .env

PACKAGE = "shoxx_twitch_bot"
LOG_DIR = REPO_ROOT / "logs"
LOG_FILE = LOG_DIR / "bot.log"
MAX_BYTES = 1_000_000
KEPT_FILES = 5
DEFAULT_LEVEL = "INFO"
LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR")

CONSOLE_FORMAT = "%(asctime)s %(levelname)-7s %(short_name)s: %(message)s"
CONSOLE_TIME = "%H:%M:%S"
FILE_FORMAT = "%(asctime)s %(levelname)-7s %(short_name)s: %(message)s"
FILE_TIME = "%Y-%m-%d %H:%M:%S"


class _ShortName(logging.Filter):
    """Adds `short_name`: 'main' for the logger 'shoxx_twitch_bot.bot.main'. Other names stay whole."""

    def filter(self, record: logging.LogRecord) -> bool:
        name = record.name
        record.short_name = name.rsplit(".", 1)[-1] if name.startswith(PACKAGE + ".") else name
        return True


def chosen_level(setting=None) -> tuple:
    """(level name, problem). `setting` is the wanted level, by default the setting LOG_LEVEL.
    An unknown or empty value gives the default; `problem` then says what was wrong, else it is None."""
    raw = os.getenv("LOG_LEVEL") if setting is None else setting
    name = (raw or "").strip().upper()
    if not name:
        return DEFAULT_LEVEL, None
    if name not in LEVELS:
        return DEFAULT_LEVEL, f"LOG_LEVEL '{raw}' is not one of {', '.join(LEVELS)}; using {DEFAULT_LEVEL}"
    return name, None


def _own_handlers(root: logging.Logger) -> list:
    return [handler for handler in root.handlers if getattr(handler, "_shoxx_bot", False)]


def setup_logging(level=None, log_file=LOG_FILE, stream=None) -> None:
    """Send the bot's messages to the console and to the log file. Safe to call again:
    a second call only sets the level.

    level     a level name; by default the setting LOG_LEVEL, or INFO
    log_file  where the file goes; None for no file
    stream    where the console lines go; by default sys.stdout
    """
    name, problem = chosen_level(level)
    root = logging.getLogger()
    package_logger = logging.getLogger(PACKAGE)
    package_logger.setLevel(name)

    if not _own_handlers(root):
        handlers = []
        stream = stream if stream is not None else sys.stdout
        if stream is not None:                      # a program without a console has no stdout
            console = logging.StreamHandler(stream)
            console.setFormatter(logging.Formatter(CONSOLE_FORMAT, CONSOLE_TIME))
            handlers.append(console)
        file_problem = None
        if log_file is not None:
            try:
                os.makedirs(os.path.dirname(str(log_file)), exist_ok=True)
                to_file = logging.handlers.RotatingFileHandler(
                    str(log_file), maxBytes=MAX_BYTES, backupCount=KEPT_FILES, encoding="utf-8", delay=True)
                to_file.setFormatter(logging.Formatter(FILE_FORMAT, FILE_TIME))
                handlers.append(to_file)
            except OSError as exc:
                file_problem = f"No log file: {exc}"
        for handler in handlers:
            handler._shoxx_bot = True
            handler.addFilter(_ShortName())
            root.addHandler(handler)
        if root.level == logging.NOTSET or root.level > logging.WARNING:
            root.setLevel(logging.WARNING)          # the libraries: warnings and errors only
        if file_problem:
            package_logger.warning(file_problem)

    if problem:
        package_logger.warning(problem)


def remove_logging() -> None:
    """Take the handlers of setup_logging() away again and close the file. For the tests."""
    root = logging.getLogger()
    for handler in _own_handlers(root):
        root.removeHandler(handler)
        handler.close()
