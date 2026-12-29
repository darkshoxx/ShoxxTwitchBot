# Changelog

All notable changes to this project are listed here, newest first.
The version number lives in `pyproject.toml`. `stream-overlay/package.json` and its lock file follow it.

## 1.5.0 - 2026-12-27

### Added

- `!start` (owner only), the button address `POST /queue/start` and a button on the queue control page: sets the Twitch category for the entry at the top of the queue and launches its shortcut, as `!next` does for the entry it moves to. Nothing is finished and no shortcut is removed, so it can be repeated.

### Changed

- New look for every overlay page. The pages no longer share one glowing dark card; text is larger and no longer set in the accent colour; apart from the background nothing moves unless an event arrives. Names and words are set in Inter, numbers in JetBrains Mono; Orbitron is no longer used. Refresh the browser sources in OBS to see it.
  - Alerts: one coloured band with the name and an edge around it, as wide as its sentence, up to 760 px (was 560). The framed video has the game frame's line. The Pokémon picture stands about 150 px above its band. Check in OBS that nothing in the scene is covered.
  - Bingo board: one card with grid lines; a called square gets a stamp behind its label (a bauble in the Christmas theme), a completed line a bar. The board is taller: set its browser source in OBS to 400 x 600 (was 400 x 420). Each label gets the largest text at which no word is split.
  - Called squares: a two-column list, newest first; rows and text shrink as the list grows, up to 36 squares, and the text also shrinks until no label is cut.
  - Game frames: one line of 6 px running from one theme colour to the other (was a line of 2 px), so 4 px more of the picture's edge is covered on each side.
  - HUD: text without boxes. The song line appears when the first song arrives.
  - Queue: a list with the current entry set larger. It now follows the theme (it showed the regular colours in the Christmas theme).
  - Chat: one block per message with a disc of the name's first two letters; roles are written as words. The test message at start is gone.
  - Webcam frame: a slightly heavier line and dashed ring, standing still; it flashes once on a follow, a sub or a raid. The name plate has a solid fill and pointed ends. The colour key in OBS stays as it is.
  - Notescam and LiveSplit: a plain frame of 4 px; the notescam has a small "Notes" tab.
  - Background: the same moving pattern, dimmer and half as fast; scanlines, the drifting haze and the bright ring on the glyphs are gone.
  - Control pages (hub, queue control, bingo plugboard): a plain tool look; some buttons are regrouped and reworded.
- `public/css/tokens.css`: new colours for text on dark (`--major-ink`, `--minor-ink`) and for text on a coloured area (`--on-major`, `--on-minor`), and a small set of gradients (`--grad-shade`, `--grad-stamp`, `--grad-backing`, `--grad-signature`). The glow, shadow and shine tokens that no page uses any more are deleted, as are the `.border-glow-*` and `.scanlines` classes and the Orbitron font.
- The notescam frame follows OBS. When the overlay server connects to OBS it takes over whether the notescam source is switched on, and the toggle switches from what OBS shows at that moment. Before, the frame always started switched off, so with the source on in OBS both had to be toggled once to get them in step.
- At start the bot leaves the webcam switched on in every case. It asks OBS whether the webcam source is on: if so it is switched off and on again as before, if not it is switched on. Before, a webcam that was off stayed off.

## 1.4.0 - 2026-12-27

Result of code review task 13 (logging).

### Added

- The bot has a log (`src/shoxx_twitch_bot/log.py`). Its messages have a level (`ERROR`, `WARNING`, `INFO`, `DEBUG`) and a time, and go to OBS's script log window as before and, new, to `logs/bot.log` (1 MB per file, the last five kept).
- Optional setting `LOG_LEVEL` in `.env`. The default is `INFO`.
- The demo queue reports what it does (entered, left, done, opened, closed) and no longer hides three kinds of error: a queue file that cannot be read, an overlay server that does not answer when asked whether the queue is open, and one that could not be told about a change. What the queue does in these cases is unchanged.
- Unexpected errors are logged with the place in the code where they happened.

### Changed

- The bot's lines look different: `14:03:22 INFO    main: text` instead of `[MAIN LOG] text`.
- The script log window is quieter. Every chat message and every check on it is now `DEBUG` and not shown by default; chat messages are therefore not kept in the log file unless `LOG_LEVEL=DEBUG` is set. Moderation actions are still shown.
- The tools and the overlay server are unchanged.

## 1.3.1 - 2026-12-27

Result of code review task 12 (continuous integration).

### Added

- Automated checks on GitHub (`.github/workflows/tests.yml`): on every push, lint, all Python tests and the server tests run on a Windows machine provided by GitHub, and again on the repo owner's own Linux machine.
- Releases (`.github/workflows/release.yml`): pushing a version tag runs the checks and then publishes a release on GitHub with that version's section of this file as its text.
- `requirements-linux.lock`: the package list for the Linux run of the checks.
- Test category `windows` for tests that need Windows itself; they are skipped on other systems.

### Changed

- `bot/wheel.py` loads on a system without the Windows package `pywin32`. On Windows nothing changes. Elsewhere the functions that move the wheel's window cannot work; everything else does.

## 1.3.0 - 2026-12-27

Result of code review task 11 (global infrastructure).

### Added

- `requirements.lock`: every Python package with its exact version, also the packages that the declared ones pull in (65 in all). Set-up now installs from it. It is made from `pyproject.toml` with uv; conda, pip and setuptools stay.
- Three settings in `.env` for the places outside the repo: `DEMOS_PATH`, `ALT_TAB_INTERFACE`, `PLAYTEST_ROOT`. Each defaults to the place on the streaming PC, so nothing has to be set there. They are defined once, in `paths.py`, instead of in five files.

### Changed

- `pyproject.toml`: the tools for tests and linting are dependency groups (`pip install --group testing`), no longer extras (`pip install -e .[testing]`). Python is stated as 3.10 only. More metadata, and a marker that makes the package index refuse an upload.
- The three `package.json` files are marked private and name the license. The render tool `transitions` has no version number of its own any more: the number is in three files instead of five.
- `flake8` is installed in the environment `TwitchBot`, like everything else.

## 1.2.3 - 2026-12-23

Addition to code review task 10.

### Security

- The overlay server answers only requests that are addressed to one of the PC's own names or addresses (`localhost`, `127.0.0.1`, its network addresses, its computer name). This closes a gap left in 1.0.0: a foreign web address that is made to point at the PC (DNS rebinding) passed the origin check. More names can be allowed with the new optional setting `OVERLAY_HOSTS` in `.env`.

## 1.2.2 - 2026-12-23

Result of code review task 10 (history, branches, vulnerable versions). Package versions only; no code changed.

### Security

- Python: `aiohttp` 3.10.5 → 3.14.5, `pillow` 10.4.0 → 12.3.0, `python-dotenv` 1.0.1 → 1.2.4. These close the known vulnerabilities of `aiohttp` and `python-dotenv`, and part of those of `pillow`.
- Overlay server: `npm audit fix` (`ws`, `express`, `body-parser`, `qs` and others, in `package-lock.json`).
- Render tools: `puppeteer` 26 in `transitions`, 25 in `intro-gen`.
- The history was scanned again for secrets (60 commits, all branches): none found.

### Known limits

- `pillow` 12.3.0 still has known vulnerabilities that are fixed only in 13.0.0, which needs a newer Python than 3.10.
- Two moderate findings remain in `nodemon`, the development helper of the overlay server.

## 1.2.1 - 2026-12-23

Addition to code review task 9. What the bot does is unchanged.

### Changed

- The ASCII filter (`!ascii`, `!asciidefault`, `!filter`) moved from `bot/main.py` and `bot/websocket_module.py` into the new `bot/ascii_filter.py`, so it can be used on its own. The bot still calls it as before.

## 1.2.0 - 2026-12-23

Result of code review task 9 (best practice): unused code removed, the wheel in its own module, imports tidied. What the bot and the server do is unchanged.

### Changed

- The wheel ("spin", autospin, the wheel program's socket and window) moved from `bot/main.py` into the new `bot/wheel.py`, so it can be used on its own. The bot still calls it as before.
- The bot uses one Twitch account. `MODERATOR_ID` is always the broadcaster's ID.
- Imports are at the top of the files and grouped; no import is repeated. flake8 reports nothing any more (10 findings before).
- Small cleanups without a change in behaviour: one loop instead of four branches for the song videos, one range check for the ASCII filter values, one helper for the two queue requests to the overlay server.
- The queue file is read once at start, not twice.

### Fixed

- Stopping the bot could fail with "Event loop is closed" if the bot finished at the same moment. Seen as a test that failed about once in 200 runs.

### Removed

- The banned-terms check, which was never called, with `data/banned-terms.txt` and its example.
- `bot/websocket_module_SLOBS.py`, the unused variant for Streamlabs.
- The second bot account "BFTD" and the Opera browser registration that belonged to it. The settings `CLIENT_ID_BFTD`, `CLIENT_SECRET_BFTD`, `MODERATOR_ID` and `OPERA_PATH` in `.env` are no longer read.
- Unused names and commented-out code in `main.py`, `demo_queue.py`, `websocket_module.py`, `pokemon.py` and `server.js`.

## 1.1.3 - 2026-12-23

Result of code review task 8 (bugs). The 12 known bugs are fixed; their tests now check the right behaviour and sit with the normal tests.

### Fixed

- Pokémon: the last number of a range can now be picked, number 1025 can be asked for, and "pokemon gen0" or a type without results gives a random Pokémon instead of stopping the handling of the message.
- Spam that starts with the channel name ("@darkshoxx, ..." or "darkshoxx ...") is detected.
- A message with "tom" and "scott" plays one clip, not two.
- An empty chat message no longer stops the queue handler.
- A queue file with valid JSON that is not a queue no longer stops the bot at start; the queue starts empty.
- `stop_bot()` before the bot ever ran does nothing instead of failing. Stopping a running bot no longer leaves an unhandled error in its thread.
- `files_writer.py` only runs when started as a program, not when imported.
- `discord_scraper` can be imported and shows its help without `GUILD_ID` and `DISCORD_USER_ID`; if they are missing or not numbers it says so, and names `.env` as the place to set them.
- Banned terms: an empty line in the file no longer matches every message with a double space, and a message with two banned terms is deleted once.

### Changed

- **`!enter` works differently.** `!enter` puts the viewer into the queue under their own name, and the answer says how to name the game: `!enter <game name>`. That command names the viewer's submission that has no name yet; typed without an earlier `!enter` it makes a submission with the name at once. The bot no longer takes the viewer's next chat message as the game name, and no longer waits 60 seconds for it.
- Banned terms are matched without regard to capitals and to punctuation around a word ("Badword!" matches `badword`). They still do not match inside longer words.
- If one of the bot's message checks fails, the failure is printed and the remaining checks still run for that message.
- The overlay server's route `POST /set/:source/:value` is switched off and marked as stale. It called a function that no longer exists, and a single request ended the server.
- README: the set-up now includes creating the conda environment; notes on running the bot outside OBS and on two features that are switched off.

## 1.1.2 - 2026-12-23

Result of code review task 7 (naming and README). Names were changed and every reference updated. No change to what the code does.

### Changed

- **Two settings in `.env` have new names:** `GOOGLE_TOKEN` is now `GOOGLE_CLIENT_ID`, and `USER_ID` is now `DISCORD_USER_ID`. The file has to be edited by hand.
- Renamed folders and files: `stream-overlay/tools/` to `stream-overlay/render-tools/`; in it `tranisitions` to `transitions` and `IntroGen` to `intro-gen`; `replay_check.js` to `replay-check.js`; `data/current_queue.json` to `current-queue.json`; `data/banned_terms.txt` to `banned-terms.txt`; the mask `HexMask400400.png` to `hex-mask-400.png`. A transition file or mask used by OBS has a new path.
- In the bot, the 15 message checks named `test_...` are now named `check_...`, and `test_command` is `reply_command`. The chat command itself is still `!reply`.
- Constants are written in upper case (`SCENE_DICT`, `OOT_SONG_DICT`, `POKETYPES` and others).
- `README.md` is written new and describes the project as it is now.

### Fixed

- `alerts.html` asked for `bingo.mp4`; the file is `Bingo.mp4`. This only worked because Windows ignores case in file names.

## 1.1.1 - 2026-12-23

Result of code review task 6 (repo structure). Files were moved and the references to them updated. No change to what the code does, but the way it is started has changed.

### Changed

- The Python code is now a package in `src/shoxx_twitch_bot/`, with the bot in `bot/` and the offline tools (formerly `demo_tools/` and `sync_bingo_labels.py`) in `tools/`. Install it once with `pip install -e .`.
- **OBS loads `obs_script.py` in the repo root** instead of `main.py`. The script entry in OBS has to be set again.
- **Start commands.** The bot outside OBS: `python -m shoxx_twitch_bot.bot.main`. A tool: `python -m shoxx_twitch_bot.tools.<name>`, for example `python -m shoxx_twitch_bot.tools.sync_bingo_labels`.
- All data files are in the new folder `data/`: `banned_terms.txt`, `bingo-labels.txt`, `files.txt`, `current_queue.json`, `done.txt`, `pokelog.txt`. The overlay server no longer hands any of them out as static files.
- The render tools moved out of the served folder: `stream-overlay/public/tranisitions/` and `demo_tools/IntroGen/` are now in `stream-overlay/tools/`. A transition file used by OBS has a new path.
- IntroGen uses the overlay server's `tokens.css` instead of its own older copy. The next render of the intro uses the overlay's current colours.
- One Python environment (`TwitchBot`) for everything. The optional dependency group `tools` is gone; its packages are in the main list.
- `requests` raised from 2.32.3 to 2.34.2, because the Google client needs 2.33 or later. `numpy` is pinned to 2.1.2, the version already installed with OpenCV.
- The Google login file of `upload_playtests` is expected at `token.json` in the repo root, no longer in `demo_tools/`.
- The rendered transition videos (`.webm`) are no longer tracked. They are made by `stream-overlay/tools/tranisitions/capture.js`.

### Added

- `src/shoxx_twitch_bot/paths.py`: the one place that says where the repo's folders are.
- `data/example/`: small made-up samples of the data files.

### Removed

- Files nothing used: `pokename_new.wav`, the folder `output/`, old copies of `current_queue.json` and `done.txt` under `stream-overlay/public/assets/`, and `placeholder.txt` there.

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
