"""paths.py: the places outside the repo, and the settings in .env that replace them."""
from pathlib import Path, PureWindowsPath

import pytest

from shoxx_twitch_bot import paths


def test_setting_replaces_the_default(monkeypatch):
    monkeypatch.setenv("SOME_FOLDER", r"E:\elsewhere\demos")
    assert paths.setting_path("SOME_FOLDER", r"C:\default") == Path(r"E:\elsewhere\demos")


@pytest.mark.parametrize("value", [None, "", "   "])
def test_missing_or_empty_setting_gives_the_default(monkeypatch, value):
    if value is None:
        monkeypatch.delenv("SOME_FOLDER", raising=False)
    else:
        monkeypatch.setenv("SOME_FOLDER", value)
    assert paths.setting_path("SOME_FOLDER", r"C:\default") == Path(r"C:\default")


def test_spaces_around_a_setting_are_dropped(monkeypatch):
    monkeypatch.setenv("SOME_FOLDER", "  E:\\with space\\demos  ")
    assert paths.setting_path("SOME_FOLDER", r"C:\default") == Path(r"E:\with space\demos")


def test_the_three_outside_places_are_paths():
    for place in (paths.DEMOS_PATH, paths.ALT_TAB_INTERFACE, paths.PLAYTEST_ROOT):
        assert isinstance(place, Path)
        assert PureWindowsPath(place).is_absolute()     # the defaults are Windows paths on any system


@pytest.mark.integration
def test_the_programs_take_their_places_from_paths():
    """One place per setting: the bot and the tools read the same names."""
    from shoxx_twitch_bot.tools import files_writer, playtest_editor, playtest_paths

    assert files_writer.DEMOS_PATH is paths.DEMOS_PATH
    for inside in (playtest_editor.CSV_PATH, playtest_editor.VODS_DIR, playtest_editor.OUT_DIR,
                   playtest_editor.ASSETS_DIR, playtest_paths.THUMBS_DIR):
        assert paths.PLAYTEST_ROOT in inside.parents
