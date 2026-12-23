"""Where the repo's folders are. The one place that knows how the repo is laid out.

The project is run from its repo (installed with `pip install -e .`), not from a copy
somewhere else: the data, the secrets and the overlay server all live in the repo.
"""
from pathlib import Path

# src/shoxx_twitch_bot/paths.py -> the repo root is three levels up
REPO_ROOT = Path(__file__).resolve().parents[2]

# Data that is read or written while the programs run. Never served by the overlay server.
DATA_DIR = REPO_ROOT / "data"

# The Node overlay server and the files it serves.
OVERLAY_DIR = REPO_ROOT / "stream-overlay"
VIDEOS_DIR = OVERLAY_DIR / "public" / "assets" / "videos"

# Secrets and settings. Ignored by version control.
ENV_FILE = REPO_ROOT / ".env"
