# ShoxxTwitchBot

The automation behind the darkshoxx Twitch stream. It has three parts:

- **Chat bot** (Python). Moderates chat, plays video clips on chat triggers, makes "Who's that Pokémon" videos on demand, spins a wheel and runs the demo queue. It runs inside OBS as a script, or on its own.
- **Overlay server** (Node). Serves the pages OBS shows as browser sources, passes events from the bot to them, and offers buttons for a Stream Deck and a tablet.
- **Tools** (Python and Node). Run by hand between streams: build the demo list, sync the bingo squares, cut playtest videos, collect game data from Discord and Steam, make thumbnails, upload to YouTube, render the intro and the scene transitions.

The project is built for one streaming PC running Windows. Three places outside the repo default to folders on that PC and can be changed in `.env` (see "Places outside the repo").

## Folder layout

```
ShoxxTwitchBot/
├── obs_script.py              the file OBS loads; hands over to the bot
├── pyproject.toml             Python project file: version, dependencies, test settings
├── requirements.lock          every Python package with its exact version
├── requirements-linux.lock    the same list for Linux, used by the automated checks only
├── .github/                   the automated checks and the release (see "Automated checks")
├── src/shoxx_twitch_bot/
│   ├── paths.py               where the repo's folders are, and the places outside it
│   ├── log.py                 where the bot's log messages go
│   ├── bot/                   the chat bot
│   └── tools/                 the Python tools
├── logs/                      the bot's log files (made by the bot; not in version control)
├── data/                      files the programs read and write (see "Data files")
│   └── example/               small made-up samples of those files
├── stream-overlay/
│   ├── server.js              the overlay server
│   ├── overlays/              one HTML page per overlay or control panel
│   ├── public/                what the pages load: style sheets, scripts, masks, videos
│   ├── render-tools/          intro-gen/ and transitions/, the two Node render tools
│   └── tests/
├── external/WhoDisPokemon/    git submodule: makes the Pokémon videos
├── tests/                     Python tests: bot/ and tools/
└── code_review/               reports of the code review
```

The rule: each part has its own folder; data lives in `data/` and never in a folder the server hands out; the top level holds only files that concern the whole project.

## What you need

| Program | Version in use | Needed for |
|---|---|---|
| Python | 3.10 (conda environment `TwitchBot`) | bot and tools. OBS must be set to use the same Python. |
| Node.js | 24 or later | overlay server and render tools |
| OBS Studio, with its WebSocket server on port 4455 | 32.2.1, 64 bit | bot and overlay server |
| ffmpeg and ffprobe, on the PATH | | Pokémon videos, playtest videos, render tools |
| LiveSplit, with LiveSplit Server on port 16834 | 1.8.37 | the LiveSplit overlay |

While running, the project talks to Twitch, StreamElements, the PokéAPI, Google Fonts, and for the tools Discord, Steam, bingobaker and YouTube.

## Set-up

```
git clone --recurse-submodules https://github.com/darkshoxx/ShoxxTwitchBot.git
cd ShoxxTwitchBot

conda create -n TwitchBot python=3.10
conda activate TwitchBot
pip install -r requirements.lock
pip install -e . --no-deps
pip install -e external/WhoDisPokemon

cd stream-overlay
npm ci
```

`requirements.lock` holds every Python package with its exact version, including the tools for tests (`pytest`, `coverage`) and for linting (`flake8`). For the render tools run `npm ci` in `stream-overlay/render-tools/transitions/` and in `stream-overlay/render-tools/intro-gen/`.

To change a Python package: change its version in `pyproject.toml`, then make both lock files again with [uv](https://docs.astral.sh/uv/) (the command is at the top of each file) and run the two `pip install` lines again.

### Twitch application

The bot speaks through a Twitch application that you register once.

1. Log in at <https://dev.twitch.tv/> with the account the bot should speak as. The account needs two-factor authentication.
2. In the console choose "Register Your Application": any name, redirect URL `http://localhost:17563`, category "Chat Bot", client type "Confidential".
3. Under "Manage" copy the client ID and create a client secret. Both go into `.env` (next section).

The first start opens a browser window to approve the bot. The login is then kept in `user_token.json` in the repo root.

### Settings: the `.env` file

Create a file named `.env` in the repo root. It holds secrets and is ignored by version control. Write one `NAME=value` per line.

| Name | What it is | Used by |
|---|---|---|
| `CLIENT_ID_SHOXX`, `CLIENT_SECRET_SHOXX` | client ID and secret of the Twitch application | bot |
| `BROADCASTER_ID` | Twitch user ID of the channel | bot |
| `OBS_PW` | password of the OBS WebSocket server | bot, overlay server |
| `OVERLAY_KEY` | a long random text; lets other devices reach the bingo pages (see below) | overlay server |
| `OVERLAY_HOSTS` | optional: more names the server answers to, comma separated, without the port (see below) | overlay server |
| `LOG_LEVEL` | optional: how much the bot logs. `DEBUG`, `INFO` (the default), `WARNING` or `ERROR` (see "The bot's log") | bot |
| `DISCORD_TOKEN` | token of the Discord bot | `discord_scraper` |
| `GUILD_ID` | ID of the Discord server | `discord_scraper` |
| `DISCORD_USER_ID` | your own Discord user ID; only your reactions mark messages | `discord_scraper` |
| `GOOGLE_CLIENT_ID`, `GOOGLE_SECRET` | client ID and secret of a Google OAuth client of type "Desktop app" | `upload_playtests` |

The Google login of `upload_playtests` is kept in `token.json` in the repo root.

### Places outside the repo

Three places are outside the repo. Each has a default, the place on the streaming PC, so nothing has to be set there. On another PC, or after moving a folder, set the name in `.env`.

| Name | What it is | Default | Used by |
|---|---|---|---|
| `DEMOS_PATH` | folder with the day's demo shortcuts | `C:\Users\Daniel\Desktop\Weekend Demos\usual Demos` | bot (`!next`), `files_writer` |
| `ALT_TAB_INTERFACE` | file through which the bot hands a viewer's name to the separate project Alt-Tab-Randomizer | `C:\Code\GithubRepos\Alt-Tab-Randomizer\interface.txt` | bot |
| `PLAYTEST_ROOT` | folder of the playtest videos, with the subfolders `VODs`, `Playtesting Videos`, `Assets` and `Thumbnails` | `D:\DANVID\darkshoxx\Demos + Puzzles` | playtest tools |

The defaults are in `src/shoxx_twitch_bot/paths.py`.

## Running

### The stream, in OBS

In OBS open Tools > Scripts and add `obs_script.py` from the repo root. When the script loads, it starts the overlay server in its own window and then the bot. Removing the script, or closing OBS, stops both.

The server window lists every page and button address. The pages are added in OBS as browser sources, for example `http://localhost:3000/alerts`.

When the bot starts, it restarts the webcam source `BGRemoved Facecam` and leaves it switched on, whether it was on or off before.

### Moving through the queue

Owner only, in chat, on the queue control page (`http://localhost:3000/queue-control`) or as a Stream Deck button:

| Chat | Button address (POST) | What it does |
|---|---|---|
| `!next` | `/queue/next` | finishes the current entry (for a demo: removes its shortcut), then sets the Twitch category for the following entry and launches its shortcut |
| `!start` | `/queue/start` | sets the Twitch category for the current entry and launches its shortcut. Nothing is finished or removed, so it can be repeated: use it for the first game of the day, or to pick up again after the queue changed |
| `!set` | | sets the Twitch category only: for the current entry, or with `!set <game>` for any game |

### The bot without OBS

```
conda activate TwitchBot
python -m shoxx_twitch_bot.bot.main
```

Press Enter to stop it. Started this way, the bot does not start the overlay server.

The bot is made to run inside OBS. Started this way it answers chat, but the wait for the Enter key holds up the part that plays the video queue and listens to the queue control page, so those stand still. Use it for a quick check only.

### The bot's log

The bot writes what it does to two places:

- **OBS's script log window** (Tools > Scripts > Script Log), or the console when started without OBS: `14:03:22 INFO    main: Joining room: darkshoxx`. After the time come the level and the file of the bot that wrote the line.
- **`logs/bot.log`** in the repo, with the date. At 1 MB a new file starts; the last five are kept (`bot.log.1` to `bot.log.5`). The folder is not in version control.

| Level | Meaning |
|---|---|
| `ERROR` | something failed and a feature did not work; where it helps, with the place in the code |
| `WARNING` | unexpected, but handled: for example the overlay server did not answer |
| `INFO` | what the bot did: started, a video queued, a queue command, a moderation action with the offending message |
| `DEBUG` | detail for finding a fault: every chat message with the viewer's name, and every check on it |

`INFO` and above are written. To see the detail, set `LOG_LEVEL=DEBUG` in `.env` and reload the script; the log file then also holds the whole chat. The tools and the overlay server do not use this log: the tools talk to you in the console, the server has its own window.

### The overlay server on its own

```
cd stream-overlay
node server.js
```

Started this way, the server does not read `.env`. Set `OBS_PW` and `OVERLAY_KEY` in the shell first if they are needed.

### Stream Deck and tablet

- Only the streaming PC itself may use the server. The Stream Deck buttons call addresses such as `http://localhost:3000/queue/next`. **All button addresses must be sent as POST**; a plain web link (GET) is refused.
- Another device, such as a tablet, can reach the bingo pages only, and only with the key. Open this once on the device: `http://<address of the PC>:3000/bingo-plugboard?key=<OVERLAY_KEY>`. The device keeps the key for a year. Without `OVERLAY_KEY` in `.env`, no other device gets in.
- The server answers only when it is addressed by one of the PC's own names: `localhost`, `127.0.0.1`, the PC's network addresses, or its computer name (also with `.local`). Any other name in the address gets "Forbidden host". If the PC is reached under another name, for example one set in the router, add it to `OVERLAY_HOSTS` in `.env`.

### The tools

All Python tools run in the same environment, from the repo root:

| Command | What it does |
|---|---|
| `python -m shoxx_twitch_bot.tools.files_writer` | Builds `data/files.txt`, the list of today's demos, from the shortcut folder on the Desktop. Has no options and writes at once. |
| `python -m shoxx_twitch_bot.tools.sync_bingo_labels` | Downloads the bingo squares from bingobaker into `data/bingo-labels.txt` and tells the running server to reload them. `--dry-run` shows the difference only. |
| `python -m shoxx_twitch_bot.tools.playtest_editor` | Cuts the playtests listed in `Timestamps.csv` out of the stream recordings and adds intro and outro. `--dry-run` shows the plan. |
| `python -m shoxx_twitch_bot.tools.discord_scraper --csv` | Collects each game's data from the Discord forum and from Steam. |
| `python -m shoxx_twitch_bot.tools.make_thumbnails` | Turns the Steam images into YouTube thumbnails. |
| `python -m shoxx_twitch_bot.tools.upload_playtests` | Uploads the cut videos to YouTube. `--dry-run` uploads nothing; `--limit 1` uploads one. |

Each of the last five explains its options with `--help`.

The two Node tools:

- `stream-overlay/render-tools/intro-gen/`: `node intro/render.mjs` renders the intro video; `node intro/render.mjs --serve` shows a live preview. It uses the overlay's own colours from `stream-overlay/public/css/tokens.css`.
- `stream-overlay/render-tools/transitions/`: `node capture.js` renders the scene transition as a `.webm` file for OBS. The rendered files are not kept in version control.

## Data files

Everything is in `data/`. `data/example/` shows the format of each file.

| File | Who writes it | Kept in version control |
|---|---|---|
| `bingo-labels.txt` | `sync_bingo_labels` (the previous version is kept as `.bak`) | yes |
| `files.txt` | `files_writer` | no |
| `current-queue.json` | the bot: the demo queue as it is now | no |
| `done.txt` | the bot: the demos that were played | no |
| `pokelog.txt` | the bot: the Pokémon that were asked for | no |

The video clips are in `stream-overlay/public/assets/videos/` and are not kept in version control.

## Tests

```
conda activate TwitchBot
python -m pytest                     # 564 Python tests

cd stream-overlay
npm test                             # 62 tests of the server's access rules
```

No test talks to Twitch, OBS or the internet, reads `.env`, or writes into the repo (no log file either). A subset is picked with `-m`, for example `python -m pytest -m "fast and critical"` or `-m "not known_bug"`. A test for a bug that is known and not fixed yet goes into a `known_bugs/` folder next to the other tests of its part; at the moment there is none.

Coverage: `python -m coverage run -m pytest`, then `python -m coverage report`.

Lint: `python -m flake8`, from the repo root; the settings are in `.flake8`.

### Automated checks

GitHub runs the same commands on every push (`.github/workflows/tests.yml`); the results are on the repo's "Actions" page.

- **Full check (Windows):** on a Windows machine provided by GitHub, installed from `requirements.lock` as described under "Set-up". Lint, all Python tests with coverage, the server tests. This is the run that counts.
- **Quick check (Linux):** the same on the repo owner's own Linux machine, installed from `requirements-linux.lock`. Tests marked `windows` are skipped there. This job never runs for pull requests, because the repo is public and the machine is private.

### Releases

Pushing a tag that is a version number, such as `1.3.1`, starts `.github/workflows/release.yml`: it runs the checks, makes sure the tag is the version in `pyproject.toml`, and publishes a release on GitHub whose text is that version's section of `CHANGELOG.md`.

## Known limits

- Windows only: the bot uses Windows interfaces to start programs and, for the wheel, to find and switch windows.
- The wheel (the chat command "spin") is in `bot/wheel.py`, apart from the rest of the bot. The wheel program itself is a separate project and has not been used for years; without it, a "spin" is answered in chat and nothing spins. Autospin is paused.
- The ASCII filter for the webcam (`!ascii`, `!asciidefault`, `!filter`) is in `bot/ascii_filter.py`, also apart from the rest of the bot. It works, but is not in use on stream at the moment.
- Python 3.10 only: the package versions have been tried on no other.
- The overlay server speaks plain HTTP. Use it on the home network only.
- The overlay server's `/set` route (forcing a layout element on or off) is switched off; its code is kept in `server.js`, marked as stale.

## More

- `CHANGELOG.md` lists what changed in each version.
- `code_review/` holds the reports of the code review this repo is going through.
- Licence: MIT, see `LICENSE`.
