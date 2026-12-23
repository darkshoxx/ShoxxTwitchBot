"""tools/playtest_paths.py (matching games to scraped data) and tools/files_writer.py."""
import ast
import importlib
from pathlib import Path

import pytest

from shoxx_twitch_bot.tools import playtest_paths as pp


# ── playtest_paths ────────────────────────────────────────────────────────────
@pytest.mark.parametrize("text, key", [
    ("Destroy The Moon!", "destroythemoon"),
    ("  Pokémon: Café  ", "pokemoncafe"),
    ("Slag Run 2", "slagrun2"),
    ("", ""),
    (None, ""),
])
def test_norm_key(text, key):
    assert pp.norm_key(text) == key


DATA = {
    "Slag Run - Dev Co": {"index": "1", "steam_url": "one"},
    "Slag Run 2 - Dev Co": {"index": "2", "steam_url": "two"},
    "Other Game - Studio": {"index": None, "steam_url": "three"},
}


def test_record_found_by_exact_name():
    assert pp.find_record(DATA, None, "Slag Run - Dev Co") == (DATA["Slag Run - Dev Co"], "")


def test_record_found_by_index():
    record, note = pp.find_record(DATA, "2", "Slag Run Two - Dev Co")
    assert record is DATA["Slag Run 2 - Dev Co"]
    assert note == "found by Index 2 (entry 'Slag Run 2 - Dev Co')"
    assert pp.find_record(DATA, 1, "Slag Run - Dev Co") == (DATA["Slag Run - Dev Co"], "")


def test_index_is_ignored_when_the_names_do_not_look_alike():
    record, note = pp.find_record(DATA, "1", "Completely Different - Somebody")
    assert record is None
    assert note.startswith("closest entry in the data file: '")


def test_record_found_ignoring_case_and_punctuation():
    record, note = pp.find_record(DATA, None, "other game: studio")
    assert record is DATA["Other Game - Studio"]
    assert note == "found as 'Other Game - Studio' (differs in case/spacing)"


@pytest.mark.critical
def test_similar_names_are_never_mixed_up():
    record, note = pp.find_record(DATA, None, "Slag Run 3 - Dev Co")
    assert record is None
    assert "closest entry in the data file" in note


def test_empty_data_file():
    assert pp.find_record({}, "1", "Anything") == (None, "the data file is empty")


# ── files_writer ──────────────────────────────────────────────────────────────
@pytest.fixture
def files_writer():
    from shoxx_twitch_bot.tools import files_writer
    return files_writer


def test_importing_files_writer_does_nothing(files_writer, capsys):
    """Was known bug KB12: the file ran on the real demo folder the moment it was imported,
    and rewrote the real files.txt. Now it only runs when started as a program."""
    capsys.readouterr()
    importlib.reload(files_writer)               # runs the file's top level again
    assert capsys.readouterr().out == ""         # no "Scanning folder ...": nothing was processed

    tree = ast.parse(Path(files_writer.__file__).read_text(encoding="utf-8"))
    top_level_calls = [node for node in tree.body if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call)]
    assert top_level_calls == []


def test_demo_files_become_labels(files_writer, tmp_path):
    demos = tmp_path / "demos"
    demos.mkdir()
    for name in ("Slag Run Demo.lnk", "demo  of   Things.url", "Demonstration.exe", "Plain.lnk"):
        (demos / name).write_bytes(b"")
    (demos / "a folder").mkdir()
    target = tmp_path / "files.txt"
    files_writer.process_demo_files(str(demos), str(target))
    lines = target.read_text(encoding="utf-8").splitlines()
    assert sorted(lines) == ["Demonstration", "Plain", "Slag Run", "of Things"]
    assert target.read_text(encoding="utf-8").endswith("\n")


def test_empty_demo_folder_gives_an_empty_file(files_writer, tmp_path):
    demos = tmp_path / "demos"
    demos.mkdir()
    target = tmp_path / "files.txt"
    files_writer.process_demo_files(str(demos), str(target))
    assert target.read_text(encoding="utf-8") == ""


def test_missing_demo_folder_writes_nothing(files_writer, tmp_path, capsys):
    target = tmp_path / "files.txt"
    files_writer.process_demo_files(str(tmp_path / "missing"), str(target))
    assert not target.exists()
    assert "Error: Folder path does not exist" in capsys.readouterr().out


@pytest.mark.integration
def test_labels_match_what_the_queue_expects(files_writer, tmp_path):
    """The bot (demo_queue._label_from_filename) must turn a file name into the same label."""
    import re
    demos = tmp_path / "demos"
    demos.mkdir()
    names = ["Slag Run Demo.lnk", "The DEMO Game.lnk", "Two  Spaces.lnk"]
    for name in names:
        (demos / name).write_bytes(b"")
    target = tmp_path / "files.txt"
    files_writer.process_demo_files(str(demos), str(target))

    def queue_label(stem):          # copy of demo_queue._label_from_filename (not importable in this environment)
        return re.sub(r"\s+", " ", re.sub(r"\bDemo\b", "", stem, flags=re.IGNORECASE)).strip()

    assert sorted(target.read_text(encoding="utf-8").splitlines()) == sorted(queue_label(Path(n).stem) for n in names)
