# Changelog

All notable changes to this project are listed here, newest first.
The version number lives in `pyproject.toml`. The `package.json` files in `stream-overlay/` and `stream-overlay/public/tranisitions/` follow it.

## 1.1.0 - 2026-12-22

Result of code review task 5 (tests). No change to what the code does.

### Added

- Python tests in `tests/`: 314 for the bot (`tests/bot`, run in the environment `TwitchBot`) and 185 for the `demo_tools` scripts (`tests/tools`, run in the environment `tools`). Run them with `python -m pytest` in each environment. They cover 97% of the Python lines.
- Tests for the access rules of the overlay server in `stream-overlay/tests/`. Run them with `npm test` in `stream-overlay/`.
- Every Python test has a category for complexity (`unit`, `integration`), severity (`critical`, `less_critical`) and speed (`fast`, `slow`), so a subset can be run, for example `python -m pytest -m "fast and critical"`.
- Twelve known bugs are pinned down by tests in `tests/bot/known_bugs/` and `tests/tools/known_bugs/`. They are not fixed yet. The tests describe the wrong behaviour and what it should be.
- pytest and coverage settings in `pyproject.toml`.

### Changed

- The `testing` group in `pyproject.toml` names exact versions (`pytest` 9.2.0, `coverage` 7.16.2). `pytest-mock` was dropped; it is not used.

## 1.0.2 - 2026-12-22

Result of code review task 3 (dependencies). No change to what the code does.

### Changed

- All Python dependencies are declared in `pyproject.toml`, with the exact versions the bot is known to work with. The packages for the `demo_tools` scripts are the optional group `tools`.
- `pyproject.toml` states the Python version: 3.10 or later.
- `tzdata` is declared. The bot needs it on Windows and so far only had it through conda.
- `obs-websocket-js` is declared in `stream-overlay/package.json`, where it is used.
- The `package.json` files state the Node version: 24 or later.
- `package-lock.json` files are no longer ignored, so the exact Node versions are part of the repo.
- `WhoDisPokemon` is a git submodule in `external/WhoDisPokemon`, at a fixed commit.

### Removed

- `requirements.txt` and `requirements-dev.txt`. Install with `pip install -e .` (bot) or `pip install -e .[tools]` (scripts).
- The `package.json` in the repo root, with its lock file and `node_modules` folder.
- `pre-commit` as a development dependency.

## 1.0.1 - 2026-12-18

Result of code review task 2 (linting). No change to what the code does.

### Changed

- All text files use Unix line endings (LF). A new `.gitattributes` file keeps it that way.
- Trailing whitespace removed, and every text file ends with one line break.
- Python files: two blank lines around top-level functions and classes, and a few spacing corrections.
- `.flake8` is now read by flake8. It allows long lines and aligned assignments, and no longer requires plugins.

### Removed

- `.pre-commit-config.yaml`, `bandit.yaml` and `.prettierrc.yaml`. Pre-commit is no longer used.
- `todo.txt`. Its items are done.
- `done.txt` and `pokelog.txt` are no longer tracked. They are runtime files.

## 1.0.0 - 2026-12-18

First numbered version. Result of code review task 1 (security and versioning).

### Security

- Overlay server: requests from the streaming PC work as before. Any other device is refused unless it has the shared key from the environment variable `OVERLAY_KEY`. A device with the key reaches only the bingo pages, the `/bingo/*` routes, the files those pages load, and the WebSocket.
- Overlay server: requests and WebSocket connections that come from a web page other than the server's own pages are refused.
- Overlay pages: event values (alert label, title and text, chat initials) are escaped before they are shown. The escape helpers now also escape quotation marks.
- Bot: an emote id is only used if it consists of letters, digits and underscores. Otherwise the emote is shown as plain text.

### Changed

- `/queue/next`, `/queue/no`, `/queue/pick/<n>`, `/replay/check` and `/test/<type>` accept POST only. GET no longer works. Stream Deck buttons that used GET must be switched to POST.
- The project version is written in `pyproject.toml`. It is no longer derived from version control tags.

### Removed

- `setup.py` and `setup.cfg`. Their metadata moved to `pyproject.toml`.
- Runtime data files are no longer meant to be tracked: `current_queue.json` (both copies), `done.txt`, `files.txt` and `*.bak` are in `.gitignore`.
