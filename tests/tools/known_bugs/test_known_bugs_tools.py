"""KNOWN BUGS in the offline tools.

Every test here PASSES today, because it pins down the behaviour as it is now, and that
behaviour is wrong. Each test says what happens now and what should happen instead.
The bugs are fixed in a later task of the review. When a bug is fixed, its test here fails:
that is the signal to move the test to the normal tests and turn it around.

These tests are part of the normal run. Leave them out with:  -m "not known_bug"
"""
import ast
from pathlib import Path

FILES_WRITER = Path(__file__).resolve().parents[3] / "src" / "shoxx_twitch_bot" / "tools" / "files_writer.py"


def test_kb12_files_writer_runs_when_it_is_imported():
    """NOW: the last line of files_writer.py calls process_demo_files() at the top level, so
    merely importing the file reads the real demo folder and overwrites the real files.txt.
    (The tests in test_playtest_paths_and_files_writer.py have to work around this.)
    CORRECT: the call sits under `if __name__ == "__main__":`, so it only runs as a script.

    The file is read as text here, not imported, so nothing runs."""
    tree = ast.parse(FILES_WRITER.read_text(encoding="utf-8"))
    top_level_calls = [node.value.func.id for node in tree.body
                       if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call)
                       and isinstance(node.value.func, ast.Name)]
    assert top_level_calls == ["process_demo_files"]
