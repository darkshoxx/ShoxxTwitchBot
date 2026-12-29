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
- **Environments:** the bot runs in the conda environment `TwitchBot` (Python 3.10.14). Until task 6 the `demo_tools` scripts ran in the conda environment `tools` (Python 3.10.14); since task 6 everything runs in `TwitchBot`. OBS is version 32.2.1, 64 bit.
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

### Task 4: Run the existing tests

- **Report:** `4.md`.
- **2026-12-22:** skipped. The repo has no tests and no test command. Nothing was changed, so there is no version bump and no changelog entry. Version stays 1.0.2.
- **Passed on:** 16 functions in `main.py` are named `test_...` and would be picked up by pytest if a test file imported them by name (entry 4.2).

### Task 5: Write tests up to the coverage target

- **Report:** `5.md`.
- **2026-12-22, part 1:** done. 498 tests written in `tests/` (314 for the bot, run in the environment `TwitchBot`; 184 for `demo_tools`, run in the environment `tools`). All pass. Line coverage of the Python code is 97%, against a guideline of 70%. Every test is classified on complexity, severity and speed. 10 bugs found and pinned by tests in `tests/bot/known_bugs/`; none fixed. No file of the bot or the tools was changed.
  - Changed outside `tests/`: pytest and coverage settings added to `pyproject.toml`; one line added to `CLAUDE.md` at the user's request (use `conda activate` and plain `python`); pytest, pytest-mock and coverage installed in the environment `tools`.
  - The JavaScript code has no tests. The 46 access checks from task 1 are still outside the repo.
- **2026-12-22, part 2:** done. The user ruled: no business logic changes in task 5, so the change to `demo_tools/files_writer.py` is not made and becomes a known bug with a test (KB12). Two Tom Scott clips for one message is a bug (KB11). The access checks go into the repo as Node tests. `pytest-mock` is dropped. Work done at import time stays a note for later tasks. Abort by anyone, no ban for returning chatters and the spin cooldown are intended.
- **2026-12-22, part 3:** done. Two known-bug tests added (12 in total). `stream-overlay/tests/` added with 44 tests of the server's access rules, run with `npm test`. Test tool versions written into `pyproject.toml`. Final count: 499 Python tests (314 and 185), 97% line coverage, 44 server tests, all passing. Details are in `5.md` under "Part 3 record".
  - Closing steps: all tests run. README not touched. Version bumped in the second digit. Changelog entry added.
- **Version before and after:** 1.0.2 before, 1.1.0 after. The user confirmed that 1.0.2 was committed and tagged before the task started.
- **Left to the user:** optional live check, commit, push, tag `1.1.0`.
- **Left open:** the rest of the JavaScript code has no tests. Twelve known bugs wait for task 8.

### Task 6: Repo structure

- **Report:** `6.md`.
- **2026-12-23, part 1:** done. 10 entries. A target structure and a rule for what goes where are proposed, in three sizes; the recommended one moves the bot's Python files into `bot/` and all data into `data/`. Nothing was moved or changed. The four items carried forward for this task are picked up in entries 6.3 and 6.4. New since task 2: the `tokens.css` in `demo_tools/IntroGen` is no longer the same as the overlay server's.
  - Not possible for the reviewer: finding out which files are tracked. The user is asked for the file list (entry 6.6).
- **2026-12-23, part 2:** done. The user chose the largest of the three sizes: a full Python package under `src/`, against the reviewer's recommendation, because the repo is a test candidate for restructuring. Also decided: one conda environment (`TwitchBot`) for everything, IntroGen shares the overlay server's `tokens.css`, the `.webm` files are no longer tracked, all proposed leftovers are deleted. The user supplied the list of tracked files (`6_tracked_files.txt`). Two statements of part 1 were corrected; see `6.md`, "Part 2 record".
- **2026-12-23, part 3:** done, after the user's go-ahead. The Python code is the package `src/shoxx_twitch_bot` (`bot`, `tools`, `paths.py`); OBS loads the new `obs_script.py`; data is in `data/`; the two Node render tools are in `stream-overlay/tools/`. Details and deviations are in `6.md` under "Part 3 record".
  - Closing steps: all tests run and passing (500 Python tests in one run, 97% line coverage, 44 server tests). README not touched. Version bumped in the third digit. Changelog entry added.
  - Environment `TwitchBot` changed: the project and 21 packages installed, `requests` raised to 2.34.2.
- **Version before and after:** 1.1.0 before, 1.1.1 after. The user confirmed that 1.1.0 was committed and tagged.
- **Left to the user:** move `demo_tools/token.json` to the repo root, the start-up checks of the bot and of `files_writer`, the two settings in OBS (script path, transition file), the live check, commit, push, tag `1.1.1`. The checklist is at the end of `6.md`.
- **Left open:** the bot has not been started since the move. No video was rendered with the two Node tools.

### Task 7: Naming conventions and README

- **Report:** `7.md`.
- **2026-12-23, part 1:** done. 7 entries. The user reported that the checklist of task 6 is done. A scan of all Python names found three groups that break PEP 8 (16 `test_...` functions that are not tests, 9 constants in lower case, the name `l` in 7 places); one name in the JavaScript code; six file or folder names against a proposed hyphen rule, some of which reach into OBS. An outline for a new README is proposed. Nothing was changed.
- **2026-12-23, part 2:** done. The user accepted every proposed change, including the ones the reviewer had marked optional or had recommended leaving (the folder `render-tools`, the mask file, the two setting names in `.env`).
- **2026-12-23, part 3:** done. In the bot, 15 `test_...` checks renamed to `check_...` and `test_command` to `reply_command`; 9 constants in upper case; `l` renamed in 7 places; seven files or folders renamed; the code reads `GOOGLE_CLIENT_ID` and `DISCORD_USER_ID`; `README.md` written new. Details are in `7.md` under "Part 3 record".
  - Closing steps: all tests run and passing (500 Python tests, 97% line coverage, 44 server tests). Start-up check of task 6 repeated. README updated for the first time. Version bumped in the third digit. Changelog entry added.
  - flake8 findings: 10, down from 17.
- **Version before and after:** 1.1.1 before, 1.1.2 after. The user confirmed that 1.1.1 was committed, tagged and pushed.
- **Left to the user:** rename the two settings in `.env`, start `discord_scraper` and the bot once, check the transition and mask paths in OBS, the live check, read the README, commit, push, tag `1.1.2`. The checklist is at the end of `7.md`.
- **Left open:** the bot has not been started since the renames. The README's set-up steps have not been followed on an empty machine (task 8).

### Task 8: Fix bugs

- **Report:** `8.md`.
- **2026-12-23, part 1:** done. 20 entries: the 12 known bugs with a fix each, 3 bugs carried over from earlier reports, 3 found while reading `main.py` for this task (autospin never spins; outside OBS the bot's event loop is blocked by the wait for the Enter key; one failing message check stops all later ones), 3 behaviours for discussion, and the plan for the install and run check. Nothing was changed. The two new findings about autospin and the blocked loop follow from the code and have not been seen in a run.
- **2026-12-23, part 2:** done. All proposed fixes accepted; banned terms option (b); the `/set` route is kept and marked as stale; autospin is paused on purpose (no bug); the blocked loop outside OBS is not fixed (the bot is only meant to run in OBS); safety net and install check accepted. No option chosen at first for `!enter` and `discord_scraper --csv --all`; after the first hand-over the user defined a new behaviour for `!enter` (see part 3).
- **2026-12-23, part 3:** done. The 12 known bugs fixed, their tests turned around and moved to the normal tests, both `known_bugs` folders deleted. Also fixed: the unhandled cancellation in `run_bot`, the id handling of `discord_scraper`. New: `run_check` around the twelve message checks. `!enter` now takes the game name as `!enter <game name>`, before or after a plain `!enter`; the bot no longer takes the next chat message as the name. The `/set` route is commented out, because left reachable it ends the server. Details are in `8.md` under "Part 3 record".
  - Closing steps: all tests run and passing (531 Python tests, 97% line coverage, 45 server tests). README updated. Version bumped in the third digit. Changelog entry added.
  - Install and run check: done in a new conda environment and a copy of `stream-overlay/`, both removed afterwards. Passed. One gap in the README closed (creating the environment).
  - flake8 findings: 10, unchanged.
- **Version before and after:** 1.1.2 before, 1.1.3 after. The user confirmed that 1.1.2 is committed and tagged.
- **Left to the user:** the live check in OBS, one open decision (banned terms), commit, push, tag `1.1.3`. The checklist is at the end of `8.md`.
- **Left open:** `check_message_for_banned_terms` is never called, so the banned-terms file has no effect; the user decides whether to switch it on. `discord_scraper --csv --all` stays as it is (user's decision). The bot was not started by the reviewer.

### Task 9: Best practice

- **Report:** `9.md`.
- **2026-12-23, part 1:** done. 15 entries: 8 on things nothing uses (the banned-terms feature, the unused Streamlabs module, the second bot account, unused names, commented-out code), 3 on imports and the 10 remaining lint findings, 2 on small repeats, 2 listed without a proposed change. Nothing was changed. The tools and `server.js` were not read again in full.
- **2026-12-23, part 2:** done. Everything accepted. The second bot account is no longer connected to the bot. The wheel is not removed: the user asked for it to be decoupled so that it can be revived.
- **2026-12-23, part 3:** done. Removed: the banned-terms feature with its data files, the Streamlabs module, the second bot account, unused names and commented-out code. New: `bot/wheel.py` with everything about the wheel, and `tests/bot/test_wheel.py`. Imports tidied, small repeats cleaned up. Details are in `9.md` under "Part 3 record".
  - Closing steps: all tests run and passing (516 Python tests, 99% line coverage, 45 server tests). README updated. Version bumped in the second digit.
  - One fix outside the agreed report: a race in `stop_bot()` that made one test fail about once in 200 runs ("Event loop is closed"). See `9.md`, "Deviations". Changelog entry added.
  - flake8 findings: 0, down from 10.
- **Version before and after:** 1.1.3 before, 1.2.0 after. The user reported that 1.1.3 is tagged.
- **Left to the user:** four `.env` lines that can go, the live check in OBS, commit, push, tag `1.2.0`. The checklist is at the end of `9.md`.
- **Left open:** nothing. The user confirmed the live check and reported 1.2.0 as tagged.
- **2026-12-23, addition (version 1.2.1):** at the user's request the ASCII filter was moved into its own module `bot/ascii_filter.py`, like the wheel, with its tests in `tests/bot/test_ascii_filter.py`. Code moved unchanged; 517 Python tests and 45 server tests pass, flake8 0. Recorded at the end of `9.md`. Left to the user: a short live check, commit, push, tag `1.2.1`.

### Task 10: History, branches and vulnerable versions

- **Report:** `10.md`.
- **2026-12-23, part 1:** done as far as the reviewer can go. 7 entries. The reviewer's own pass covered the versions: 123 installed Python packages checked against the OSV database, `npm audit` in the three Node folders. History and branches cannot be seen by the reviewer; the report gives the commands for the user (a second `gitleaks` run, a branch listing). Nothing was changed.
- **2026-12-23, part 2:** done. The user's second history scan covered all branches: 60 commits, no leaks; the condition left open in task 1 is closed and no history rewrite is needed. Only two branches exist, `main` and `DX/Server`; nothing is unmerged. Viewer names stay in the history. Python stays at 3.10 for now. Entry 10.7 (allowed host names) is still under discussion.
- **2026-12-23, part 3:** done. `aiohttp`, `pillow` and `python-dotenv` updated in `pyproject.toml` and the environment; four packages that come in with others upgraded in the environment. The Node fixes were run by the user (`npm audit fix`, with `--force` in the two render tools).
  - Closing steps: all tests run and passing (517 Python tests, 99% line coverage, 45 server tests). Version bumped in the third digit. Changelog entry added. README unchanged (nothing about set-up or use changed).
- **Version before and after:** 1.2.1 before, 1.2.2 after. The user reported 1.2.1 as the current tag; the branch listing shows it on the last commit.
- **Left to the user:** restart OBS and remove three left-over folders in the environment, upgrade `pip`, `setuptools`, `wheel`, the live check, one test render, commit, push, tag `1.2.2`, and the merge into `main` when wanted. The list is at the end of `10.md`.
- **Left open:** `pillow` 12.3.0 keeps 63 known findings (5 critical) that only 13.0.0 closes, which needs a newer Python; Python 3.10 is past its end of life; 2 moderate findings in `nodemon`; the test renders with the new `puppeteer` are deferred by the user.
- **2026-12-23, addition (version 1.2.3):** the user reported `DX/Server` merged into `main` by fast-forward. Entry 10.7 applied at the user's request: the overlay server answers only to the PC's own names and addresses (closes the DNS rebinding gap of task 1); optional setting `OVERLAY_HOSTS`. 59 server tests pass (14 new), 517 Python tests. Plain HTTP stays a known limit. Left to the user: live check with OBS, Stream Deck and tablet, commit, push, tag `1.2.3`.
- **Both branches from now on:** `main` is fast-forwarded to `DX/Server` after each task; the review keeps `DX/Server` as its target branch.

### Task 11: Global infrastructure

- **Report:** `11.md`.
- **2026-12-27, part 1:** done. 10 entries, all of them decisions: lock file and tooling, metadata in `pyproject.toml`, dependency groups, command names, Node manifests, lint tool, machine-bound paths, license, citation file, archiving with a DOI. Nothing was changed. No tool was installed and no lock file was produced.
- **2026-12-27, part 2:** done. All recommendations accepted. No citation file and no DOI: the user stated that this repo is not going into a scientific publication; the review is a test run of the procedure. Citation is not the right frame here.
- **2026-12-27, part 3:** done. New `requirements.lock` (65 packages, made with uv, held to the installed versions). `pyproject.toml`: Python 3.10 only, dependency groups, more metadata, upload guard. Node manifests marked private with license. The places outside the repo are settings in `.env` with defaults, defined once in `paths.py`. `flake8` installed in `TwitchBot`. Details are in `11.md` under "Part 3 record".
  - Closing steps: all tests run and passing (524 Python tests, 99% line coverage, 59 server tests), also in a throwaway environment built from the lock file alone. flake8 0. README updated. Version bumped in the second digit. Changelog entry added.
- **Version before and after:** 1.2.3 before, 1.3.0 after. The user reported 1.2.3 as tagged and pushed.
- **Left to the user:** live check in OBS, commit, push, tag `1.3.0`; install uv when a package version is next changed; optionally rebuild `TwitchBot` from the lock file. The list is at the end of `11.md`.
- **For the procedure:** the citation file and the DOI should be skippable in one line for software that is not cited.

- **Left open:** nothing. The user reported 1.3.0 as tagged.

### Task 12: Continuous integration

- **Report:** `12.md`.
- **2026-12-27, before part 1:** the user set up a self-hosted runner on an Ubuntu machine and set the repo to require approval for workflows from outside contributors; workflow permissions were already read-only. All as reported by the user.
- **2026-12-27, part 1:** done. 8 entries: where the Python tests run (they need Windows, the runner is Linux), what the self-hosted runner does, which tests run when, the release workflow, the safety rules for the runner, and three optional points. Nothing was changed. Nothing was run on Linux.
- **2026-12-27, part 2:** done, by voice. All recommendations accepted, with one change by the user: the Linux runner runs every test that does not need Windows. The reviewer may read workflow runs and logs with `gh`.
- **2026-12-27, part 3:** done as far as possible before a push. New: `.github/workflows/tests.yml` (Windows job on GitHub's machine, Linux job on the user's runner, never for pull requests), `.github/workflows/release.yml` (release from a pushed version tag), `.github/scripts/release_notes.py` with tests, `requirements-linux.lock`, test category `windows`. `bot/wheel.py` loads without `pywin32`.
  - Closing steps: all tests run and passing (533 Python tests, 99% line coverage, 59 server tests); the suite also passes with `pywin32` blocked, except the one test marked `windows`. flake8 0. README updated. Version bumped in the third digit. Changelog entry added.
  - First run after the user's push: Windows passed, Linux failed in one test that needs Windows (`script_load`); the test got the `windows` marker. The Linux machine is slow (over six minutes to install), so its Python environment is now kept between runs. Second run: both jobs passed (Windows 2 min 19 s, Linux 9 min 24 s including the one-time build of the environment). The user then pushed the tag `1.3.1`: the release run passed (Windows 1 min 40 s, Linux 4 min 2 s) and release 1.3.1 is published with the changelog section as its text.
  - Not committed yet at that point: the last edits to `12.md` and this file (records of the runs).
- **Version before and after:** 1.3.0 before, 1.3.1 after.
- **Left to the user:** commit and push; the reviewer then reads the run. Tag `1.3.1` only when both jobs are green (the tag starts the release workflow). Dependabot alerts in the repo settings. Live check.
- **For the procedure:** the split "fast on push, full on pull requests" should depend on measured run times. A workflow cannot be tried before a push, so part 3 of this task needs a correction round after the hand-over.

- **Closed 2026-12-27:** the user switched on Dependabot alerts (46 open, all known from task 10: 44 `pillow`, 2 `minimatch`; parked until the Python upgrade, nothing dismissed) and did the live check in OBS. GitHub watches the packages named in `pyproject.toml`, not those in the lock files.

### Task 13: Logging

- **Report:** `13.md`.
- **2026-12-27, part 1:** done. 8 entries. No logging set-up exists: 126 `print` calls in the bot with hand-written tags, no levels, no file; `demo_queue.py` reports nothing and hides three errors; every chat message is printed. Proposed: Python's `logging`, set up in one new file, console and a rotating file. Tools and overlay server proposed to stay as they are. Nothing was changed.
- **2026-12-27, part 2:** the user accepted every recommendation and the new look of the log lines.
- **2026-12-27, part 3:** done. New `src/shoxx_twitch_bot/log.py`, called from `bot/__init__.py`: console and `logs/bot.log` (1 MB, five kept), level from `LOG_LEVEL` in `.env`, default `INFO`. The bot's `print` calls are log calls with levels (136 log calls; one `print` is left on purpose in `pokemon.py`). `demo_queue.py` logs its three formerly silent places and what the queue does. Five catch-all places log the traceback. Chat messages are `DEBUG`. 552 Python tests (19 new), coverage 99%, 59 server tests, flake8 0. Tried for real outside OBS only.
- **Version:** 1.3.1 before (tagged, release published), 1.4.0 after.
- **Left to the user:** live check in OBS (script log window, `logs/bot.log`), commit and push, tag `1.4.0` after a green run.
- **2026-12-27, run on GitHub:** run 52174518449 for the commit "Task 13: Logging" passed (Windows 2m9s, Linux 3m58s).
- **Not checked:** the bot inside OBS (the reviewer has no report of the live check yet).

### Open point on version tags (2026-12-22)

The user reported that the version number in `pyproject.toml` and the tags do not line up for one commit: the reviewer had already bumped the number to 1.0.2 for task 3 before the commit for 1.0.1 was made and tagged. The exact state of the tags has not been seen by the reviewer. From now on a task's part 3 starts only after the user has confirmed that the previous version is committed and tagged (added to the procedure).

## Carried forward to later tasks

Items found during an earlier task that belong to a later one. Each is removed from this list when its task picks it up.

Task 6 moved the files. Paths in items from tasks 1 to 5 are the old ones: the bot's files are now in `src/shoxx_twitch_bot/bot/`, the files from `demo_tools/` and `sync_bingo_labels.py` in `src/shoxx_twitch_bot/tools/`. Line numbers inside the files moved by a few lines at most.

### For every later task that touches tests

- Run both test commands in the closing steps: `python -m pytest` in the environment `TwitchBot`, and `npm test` in `stream-overlay/`. The second environment `tools` is no longer used. (From task 5, changed in task 6)
- The version number is in three files: `pyproject.toml` (line 10), `stream-overlay/package.json` (line 3) and its lock file (lines 3 and 9). (Since task 11; five files before)
- `flake8` runs in `TwitchBot` now: `python -m flake8` from the repo root. (Since task 11)
- When a Python package version changes, `requirements.lock` and `requirements-linux.lock` are made again with uv; the command is at the top of each file. (Since tasks 11 and 12)
- A pushed version tag starts the release workflow, which refuses a tag that is not the version in `pyproject.toml` and needs a changelog section for it. The tag is pushed only after the checks are green. (Since task 12)
- From task 7 on, the README is kept up to date by the closing steps.

### For task 6 (structure)

All four items were picked up in `6.md`, entries 6.3 and 6.4.

### For task 7 (naming and README)

All eight items were picked up in `7.md`.

Task 7 renamed files after task 6 moved them: `data/current-queue.json`, `data/banned-terms.txt`, `stream-overlay/replay-check.js`, `stream-overlay/render-tools/` with `transitions/` and `intro-gen/`. The `test_...` functions of `main.py` are now `check_...`.

### For task 8 (bugs)

All items were picked up in `8.md`. The user reported that 1.1.3 is tagged.

### For task 9 (best practice)

All items were picked up in `9.md`. Passed on from there:

- Task 10: `datetime.utcnow()` in `demo_queue.py` is deprecated from Python 3.12.
- Fixed paths that tie the code to one machine: done in task 11 (`11.md`, entry 11.7). They are settings in `.env` with defaults now.
- Task 13: done in 1.4.0 (the "about 400 `print` calls" noted here earlier was wrong: 211 in `src/`, 126 of them in the bot). Still open from it: the tools (85 `print` calls) and the overlay server have no log file, by decision; the levels of the bot's messages were set from reading the code and may need moving after real streams.
- For every later task: the tests switch the log set-up off and set the bot's logger to `DEBUG` (`tests/conftest.py`); a test that checks a message uses `caplog`, not printed output. Importing the bot package outside the tests creates `logs/bot.log`.
- Task 14: type hints and docstrings are patchy.
- Not for removal in any task: the stale `/set` route in `server.js` (with `OBS_SCENES` and the commented-out `setOBSSceneVisible`), autospin and the whole of `bot/wheel.py`. The user wants to keep them for a revival.
- Work at import remains: `main.py` loads `.env` and reads the client secrets, `demo_queue.py` loads the queue file. Not proposed for a change, because it would alter the start-up order.

### For task 10 (history, branches, vulnerable versions)

- Google's libraries warn that Python 3.10 is no longer supported by them and ask for 3.11 or later. Seen in the test run of the environment `tools`. (From task 5)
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

All items were picked up in `11.md`. The note from task 6 that setuptools finds no packages no longer holds: since task 6 the package is in `src/`. Passed on from there:

- Review of `WhoDisPokemon`: its metadata says MIT, but it has no `LICENSE` file; `moviepy` is in its `requirements.txt` and no file imports it.
- Task 12: the workflow can install with the README's three lines (`requirements.lock`, then the two editable installs); it needs a Windows runner (`pywin32`). Lint is `python -m flake8`.
- Task 12: the user set up a self-hosted runner for this repo on 2026-12-27, as reported by the user: an Ubuntu machine in the home network, runner name `ShoxxBuntu`, default labels only (`self-hosted`, `Linux`, `X64`), shown as idle. The repo is public, so jobs on this runner trigger on `push` only, never on `pull_request`. How much of the Python suite runs on Linux has not been tried.
- Python upgrade (open since task 10): change `requires-python` and the classifier in `pyproject.toml`, make the lock file again for the new version.
