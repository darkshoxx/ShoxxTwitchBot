# Review record: ShoxxTwitchBot

This file grows with every task of the review. The procedure is in `procedure_general.md`.

## Setup

- **Repo:** ShoxxTwitchBot
- **Target branch:** `DX/Server`
- **Repo admin and original author:** the same person
- **Who applies the changes:** the reviewer, directly in the repo (way 1 in the procedure)
- **Reviewer's limits in this repo:** no version control commands. The repo's `CLAUDE.md` forbids them and a hook enforces it. Everything that needs version control is done by the user.
- **Baseline:** tag `review-baseline`, created and pushed by the user on 2026-12-18 (report entry 1.11).
- **Version at the start:** none. Agreed starting version: 1.0.0, kept in `pyproject.toml` only (report entry 1.10). No tags exist on the remote.
- **Stage for the coverage guideline:** proven and hardened, so 70% of lines in task 5.
- **Environments:** the bot runs in the conda environment `TwitchBot` (Python 3.10.14). The `demo_tools` scripts run in the conda environment `tools` (Python 3.10.14). OBS is version 32.2.1, 64 bit.
- **Branches:** the user plans to delete all other branches and merge only the target branch into the main branch.

## Orientation scan

- **Date:** 2026-12-18
- **Request:** ignoring caches, `node_modules`, similar folders and secret folders, analyse the repo as a whole to get an overview of what it is trying to do.

### Files read in full

Listed as of the end of task 1, part 1. Files marked (task 1) were read then, not in the first scan.

- `README.md`, `.gitignore`
- `main.py`, `websocket_module.py`, `demo_queue.py`, `pokemon.py`
- `cancer_filter.py`, `no_console.py` (task 1)
- `setup.py`, `setup.cfg`, `pyproject.toml`, `requirements.txt`, `requirements-dev.txt` (task 1)
- `package.json`, `stream-overlay/package.json`, `stream-overlay/public/tranisitions/package.json` (task 1)
- `stream-overlay/server.js`
- `stream-overlay/replay_check.js` (task 1)
- `demo_tools/playtest_paths.py` (task 1)

### Files read in part

- Header and docstring only: `sync_bingo_labels.py`, `demo_tools/files_writer.py`, `demo_tools/playtest_editor.py`, `demo_tools/discord_scraper.py`, `demo_tools/make_thumbnails.py`, `demo_tools/upload_playtests.py`
- Only the parts that write event data into the page (task 1): `stream-overlay/overlays/alerts.html`, `chat.html`, `queue-control.html`, `queue-overlay.html`, `bingo-plugboard.html`

### Files not read

In scope under the procedure and still to be read. All of them were covered by the pattern searches of task 1.

- `websocket_module_SLOBS.py`
- Overlay pages: `index.html`, `background.html`, `bingo-board.html`, `bingo-called.html`, `border-4x3.html`, `border-16x9.html`, `hud.html`, `livesplit.html`, `notescam.html`, `webcam.html`
- `stream-overlay/public/js/layout.js`, `chromakey.js`, `ws-client.js`; `stream-overlay/public/css/tokens.css`, `theme.css`
- `stream-overlay/public/tranisitions/hex-stinger.html`, `hex-wave.html`, `capture.js`
- `.flake8`, `bandit.yaml`, `.pre-commit-config.yaml`, `.prettierrc.yaml`
- Data: `banned_terms.txt`, `stream-overlay/public/assets/files.txt`, `bingo-labels.txt`, `current_queue.json`, `done.txt`

### Deliberately excluded

- Secrets: `.env`, `user_token.json`, `demo_tools/token.json`
- Ignored by version control: `scratch.py`, `stream-overlay/public/assets/videos/`, `output/`, `pokelog.txt`, `.claude/`
- Dependencies and caches: both `node_modules/` folders, `__pycache__/`
- Version control internals
- Media files and lock files

### Deviations from the procedure

- The scan was not exhaustive. See "Files not read".
- The file search tool does not honour `.gitignore`, so exclusions were applied by hand, and no complete list of in-scope files was produced.
- A shell command for listing files was denied by the repo's hook because its filter text looked like a version control path. It was not reworked; the file search tool was used instead.

### Overview

The repo is the automation stack for the darkshoxx Twitch stream. It has three parts.

1. **Chat bot (Python, repo root).** `main.py` runs standalone or as an OBS script. It handles spam moderation and bans, chat-triggered video clips, on-demand Pokémon quiz videos, a wheel spin, a webcam filter and a demo queue. `websocket_module.py` holds the video queue and the links to OBS and the overlay server. `demo_queue.py` holds the queue logic and sets the Twitch category.
2. **Overlay server (Node, `stream-overlay/`).** `server.js` is an Express and WebSocket server on port 3000. It serves the overlay pages that OBS shows as browser sources, relays bot events to them, and offers Stream Deck endpoints for layout, bingo, queue and replay check.
3. **Offline tools (`demo_tools/`, `sync_bingo_labels.py`).** Scripts that build the demo list, sync bingo labels, cut playtest segments from stream recordings, collect game data from Discord and Steam, make thumbnails and upload to YouTube.

## Task log

### Task 1: Security and versioning mishaps

- **Report:** `1.md`. Records of installed versions: `1_installed_versions.txt` (Node, npm, ffmpeg) and `1_installed_versions_python310.txt` (the bot's Python environment).
- **2026-12-18, part 1:** done. The history scan for secrets was run by the user with gitleaks, because the reviewer cannot: 50 commits scanned, no leaks found (entry 1.7).
- **2026-12-18, part 2:** done. Of 12 entries: 8 accepted (1.1, 1.2, 1.3, 1.4, 1.8, 1.10, 1.11, 1.12), 1 rejected (1.5, works as intended), 3 closed without a change to the repo (1.6, 1.7, 1.9).
- **2026-12-18, part 3:** done, after the user's go-ahead. Fixes applied for entries 1.1, 1.2, 1.3, 1.4, 1.8 and 1.10. Details, checks and deviations are in `1.md` under "Part 3 record".
  - Files changed: `stream-overlay/server.js`, `stream-overlay/replay_check.js`, the overlay pages `alerts.html`, `chat.html`, `index.html`, `bingo-called.html`, `bingo-plugboard.html`, `queue-control.html`, `queue-overlay.html`, `main.py`, `.gitignore`, `pyproject.toml`.
  - Files added: `CHANGELOG.md`. Files deleted: `setup.py`, `setup.cfg`.
  - Closing steps: no tests exist yet, so none were run. README not touched (first updated in task 7). Version set to 1.0.0, no further bump. Changelog created with the 1.0.0 entry.
- **Version before and after:** none before, 1.0.0 after. The two `package.json` files with a version follow the project version.
- **New setting:** the overlay server reads the shared key for other devices from the environment variable `OVERLAY_KEY`. The user adds it to `.env`. Without it, only the streaming PC can connect.
- **Left to the user:** stop tracking the runtime files (1.8), switch the Stream Deck buttons to POST (1.2), add `OVERLAY_KEY` and open the bingo page on the tablet once with the key link (1.1), commit, push, and tag `1.0.0` (1.11).
- **Left open:** one condition on entry 1.7. The scan result counts only if the run covered all branches; the reviewer has not seen the command that was run. The fixes have been checked on a test copy of the server, not yet in a live stream setup with OBS, the tablet and the Stream Deck.

### Task 2: Linting

- **Report:** `2.md`.
- **2026-12-18, part 1:** done. 11 entries: 5 fixes, 3 decisions, 3 for information. Tools: flake8 6.0.0 and black 23.11.0 in check-only mode, `node --check`, and a style scan of 66 text files. No JavaScript, HTML or CSS linter was run, because none is installed or configured.
- **2026-12-18, part 2:** done. All 11 entries accepted. The user supplied the line ending output (`2_eol.txt`) and said pre-commit is no longer used. The user also asked for `todo.txt` to be deleted.
- **2026-12-18, part 3:** done. Line endings set to LF with a new `.gitattributes`; trailing whitespace and missing final line breaks fixed; Python blank lines and spacing fixed; `.flake8` repaired; `.pre-commit-config.yaml`, `bandit.yaml`, `.prettierrc.yaml` and `todo.txt` deleted. 31 existing files changed. Verified: the parsed structure of all 14 Python files is unchanged, and the other files differ only in whitespace. Details and deviations are in `2.md` under "Part 3 record".
  - Closing steps: no tests exist yet. README not touched. Version bumped in the third digit. Changelog entry added.
- **Version before and after:** 1.0.0 before, 1.0.1 after.
- **Correction to task 1:** the root `done.txt` was missed in `.gitignore`, and `pokelog.txt` was ignored but still tracked (entry 2.10). The user fixed both.
- **Addition to the orientation scan record:** `demo_tools/IntroGen/` was not in the record. It holds `intro/intro.html`, `intro/intro-sound.js`, `intro/render.mjs`, `public/css/tokens.css` and a `package.json` without a version (puppeteer, three). In task 2 its files were covered by the style scan and the syntax check, not read line by line.
- **Left to the user:** `git add --renormalize .`, the live check, commit, push, tag `1.0.1`.
- **Left open:** flake8 still reports 17 findings: 16 passed to tasks 7 and 9, and one deliberate comment alignment.

### Task 3: Find the correct dependencies

- **Report:** `3.md`.
- **2026-12-18, part 1:** done. 12 entries. Imports collected by script from all Python and JavaScript files and compared with the manifests and with the installed versions recorded in task 1. Nothing was installed or changed.
- **2026-12-22, part 2:** done. All 12 entries accepted. `WhoDisPokemon` becomes a git submodule (the user's suggestion), because it reads and writes files in its own folder and so cannot be an ordinary dependency. Everything on the Python side goes into `pyproject.toml`. Records: `3_whodispokemon.txt`. LiveSplit is version 1.8.37.
- **2026-12-22, part 3:** done. Python dependencies declared in `pyproject.toml` with exact versions (13 for the bot, 9 in the group `tools`), Python 3.10 or later, `tzdata` added. Both requirements files deleted. `obs-websocket-js` moved to `stream-overlay/package.json`; root `package.json`, its lock file and root `node_modules` deleted. Node 24 or later stated. Lock files no longer ignored. Verified by a dry-run install in both environments and a wheel build. Details are in `3.md` under "Part 3 record".
  - Closing steps: no tests exist yet. README not touched. Version bumped in the third digit. Changelog entry added.
  - Outside this repo, at the user's request: `SUGGESTED_CHANGES.md` written into `C:\Code\GithubRepos\who_dis_pokemon`. A full review of that repository is planned for later.
- **Version before and after:** 1.0.1 before, 1.0.2 after.
- **Left to the user:** add the submodule at `external/WhoDisPokemon`, reinstall it into the bot's environment from there, the live check (OBS connection and the Pokémon feature), commit with the three lock files, push, tag `1.0.2`.
- **Left open:** all versions are provisional until tasks 4 and 5. The three packages declared for `WhoDisPokemon` move to its own project file once that repository is reviewed.

## Carried forward to later tasks

Items found during an earlier task that belong to a later one. Each is removed from this list when its task picks it up.

### For tasks 4 and 5 (tests)

- Every version declared in task 3 is provisional and is checked against the tests. The `testing` group in `pyproject.toml` has no versions yet; task 5 records the ones it installs. (From task 3)
- flake8 and the test tools are installed in neither bot environment. (From tasks 2 and 3)

### For task 6 (structure)

- Runtime data sits inside `stream-overlay/public/`, where the overlay server serves it as static files. (From task 1, entry 1.8)
- `current_queue.json` exists twice: in the repo root, which the code uses, and under `stream-overlay/public/assets/`. (From the orientation scan)
- `done.txt` also exists twice: the root copy is the one the bot writes, the copy under `stream-overlay/public/assets/` is old. (From task 2)
- `demo_tools/IntroGen/public/css/tokens.css` is a copy of the overlay server's `tokens.css`. (From task 2)

### For task 7 (naming and README)

- The variable name `l` is used in 7 places (flake8 E741). The places are listed in `2.md`, entry 2.9. (From task 2)
- `README.md` describes only the original chat bot and is out of date. (From the orientation scan)
- The README must cover what task 1 changed: the `OVERLAY_KEY` setting and the tablet link, and that the Stream Deck routes are POST only. (From task 1, part 3)
- The folder `stream-overlay/public/tranisitions` is misspelt. (From the orientation scan)
- The README must give the install steps after task 3 (`pip install -e .`, the `tools` group, the submodule, `npm ci`), and the table of outside tools from `3.md`, entry 3.10. (From task 3)

### For task 8 (bugs)

- `stream-overlay/server.js` line 278 (line 210 before task 1): `POST /set/:source/:value` calls `setOBSSceneVisible`, which is commented out, so the route fails. (From the orientation scan)

### For task 9 (best practice)

- Lint findings left in task 2 because they need the code to run: 2 imports that look unused, 1 repeated import, 1 unused variable, 1 f-string with nothing to fill in, 4 imports not at the top of the file. The places are listed in `2.md`, entry 2.9. (From task 2)
- `websocket_module_SLOBS.py` appears to be unused, and `main.py` and `websocket_module.py` contain blocks of commented-out code. (From the orientation scan)

### For task 10 (history, branches, vulnerable versions)

- The history scan in task 1 found no secrets, so no history rewrite is needed for secrets.
- The user plans to delete all other branches, which would remove the need for a rebase plan.
- Known vulnerabilities in the recorded versions have not been looked at yet.
- Two security limits are left after task 1 (from part 3):
  - The shared key for other devices travels unencrypted, because the overlay server speaks plain HTTP. Anyone who can read the traffic on the home network can read it.
  - The origin check compares the `Origin` header with the address the request was sent to. It does not stop an attack in which a foreign web address is made to point at the streaming PC (DNS rebinding). A fixed list of allowed host names would close that.

### For task 11 (infrastructure and license)

- A `LICENSE` file exists and the metadata says MIT.
- Task 1 moved the project metadata into `pyproject.toml` and removed `setup.py` and `setup.cfg`. The choice of build and environment tool is still to be made here.
- The bot's environment is a conda environment.
- Python has no lock file: packages pulled in by the declared ones are not pinned. (From task 3)
- `pillow`, `pydub` and `ffmpeg-python` are declared in this repo on behalf of `WhoDisPokemon`. They move to that repository once it declares its own dependencies. (From task 3)
