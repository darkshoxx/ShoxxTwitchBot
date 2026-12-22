"""Set-up for the tests of the offline tools in demo_tools (run in the `tools` environment).

The tools work on fixed folders on drive D: and talk to Discord, Steam, YouTube and ffmpeg.
For every test, all folders point into a temporary folder, and the outside services are
replaced by fakes inside the test files.
"""
import importlib.util
import os
import types

import pytest

# In the `TwitchBot` environment the tools' packages are missing: skip this folder there.
HAVE_TOOLS_PACKAGES = all(importlib.util.find_spec(name) is not None for name in ("discord", "googleapiclient"))
collect_ignore_glob = [] if HAVE_TOOLS_PACKAGES else ["*.py", "known_bugs/*.py"]

if HAVE_TOOLS_PACKAGES:
    # discord_scraper.py reads these two numbers from the environment when it is imported.
    # They are made-up values; the real ones live in .env, which the tests never load.
    os.environ["GUILD_ID"] = "111"
    os.environ["USER_ID"] = "222"

    import discord_scraper
    import make_thumbnails
    import playtest_editor
    import playtest_paths
    import upload_playtests

CSV_HEADER = "Index,Game Name,Studio,Date,Video Index,Timestamp IN,Timestamp OUT,Processed,Uploaded"


@pytest.fixture(autouse=True)
def workspace(tmp_path, monkeypatch, no_outside_world):
    """Runs around every tools test: all folders of the tools point into a temporary folder."""
    videos = tmp_path / "Playtesting Videos"
    vods = tmp_path / "VODs"
    assets = tmp_path / "Assets"
    thumbs = tmp_path / "Thumbnails"
    raw = thumbs / "steam"
    for folder in (videos, vods, assets, raw):
        folder.mkdir(parents=True)
    csv_path = videos / "Timestamps.csv"
    data_path = videos / "discord_data.json"
    intro, outro = assets / "Intro.mp4", assets / "outro.mkv"
    intro.write_bytes(b"intro")
    outro.write_bytes(b"outro")
    token = tmp_path / "token.json"

    for module, values in (
        (playtest_editor, {"CSV_PATH": csv_path, "VODS_DIR": vods, "OUT_DIR": videos, "ASSETS_DIR": assets,
                           "INTRO_PATH": intro, "OUTRO_PATH": outro}),
        (playtest_paths, {"THUMBS_DIR": thumbs, "RAW_THUMBS_DIR": raw, "DATA_PATH": data_path}),
        (discord_scraper, {"THUMBS_DIR": thumbs, "RAW_THUMBS_DIR": raw, "DATA_PATH": data_path}),
        (make_thumbnails, {"THUMBS_DIR": thumbs, "RAW_THUMBS_DIR": raw}),
        (upload_playtests, {"CSV_PATH": csv_path, "OUT_DIR": videos, "DATA_PATH": data_path, "THUMBS_DIR": thumbs,
                            "CUSTOM_THUMBNAILS_DIR": thumbs, "TOKEN_PATH": token}),
    ):
        for name, value in values.items():
            monkeypatch.setattr(module, name, value)

    playtest_editor.probe.cache_clear()
    for secret in ("DISCORD_TOKEN", "GOOGLE_TOKEN", "GOOGLE_SECRET"):
        monkeypatch.delenv(secret, raising=False)

    def write_csv(*rows, header=CSV_HEADER):
        csv_path.write_text("\n".join([header, *rows]) + "\n", encoding="utf-8")

    return types.SimpleNamespace(tmp=tmp_path, videos=videos, vods=vods, assets=assets, thumbs=thumbs, raw=raw,
                                 csv=csv_path, data=data_path, intro=intro, outro=outro, token=token,
                                 write_csv=write_csv)


@pytest.fixture
def argv(monkeypatch):
    """Sets the command line a script's main() will see."""
    def set_argv(*args):
        monkeypatch.setattr("sys.argv", ["script.py", *args])
    return set_argv
