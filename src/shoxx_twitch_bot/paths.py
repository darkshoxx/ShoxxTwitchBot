"""Where the repo's folders are. The one place that knows how the repo is laid out.

The project is run from its repo (installed with `pip install -e .`), not from a copy
somewhere else: the data, the secrets and the overlay server all live in the repo.
"""
import os
from pathlib import Path

from dotenv import load_dotenv

# src/shoxx_twitch_bot/paths.py -> the repo root is three levels up
REPO_ROOT = Path(__file__).resolve().parents[2]

# Data that is read or written while the programs run. Never served by the overlay server.
DATA_DIR = REPO_ROOT / "data"

# The Node overlay server and the files it serves.
OVERLAY_DIR = REPO_ROOT / "stream-overlay"
VIDEOS_DIR = OVERLAY_DIR / "public" / "assets" / "videos"

# Secrets and settings. Ignored by version control.
ENV_FILE = REPO_ROOT / ".env"

# ── Places outside the repo ───────────────────────────────────────────────────
# Each has a default, the place on the streaming PC, and a setting in .env that replaces it.
# .env is loaded here so that the settings are known whichever program starts first.
load_dotenv(ENV_FILE)


def setting_path(name: str, default: str) -> Path:
    """The path from the setting `name`, or `default` if the setting is missing or empty."""
    return Path((os.getenv(name) or "").strip() or default)


# Folder with the day's demo shortcuts: read by files_writer, and by the bot on !next.
DEMOS_PATH = setting_path("DEMOS_PATH", r"C:\Users\Daniel\Desktop\Weekend Demos\usual Demos")

# The file through which the bot hands a viewer's name to the Alt-Tab-Randomizer.
ALT_TAB_INTERFACE = setting_path("ALT_TAB_INTERFACE", r"C:\Code\GithubRepos\Alt-Tab-Randomizer\interface.txt")

# Folder of the playtest videos, with the subfolders "VODs", "Playtesting Videos", "Assets"
# and "Thumbnails". Used by the tools only.
PLAYTEST_ROOT = setting_path("PLAYTEST_ROOT", r"D:\DANVID\darkshoxx\Demos + Puzzles")
