""".github/scripts/release_notes.py: the text of a release, taken from CHANGELOG.md."""
import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / ".github" / "scripts" / "release_notes.py"
_spec = importlib.util.spec_from_file_location("release_notes", SCRIPT)
rn = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rn)

PYPROJECT = '[build-system]\nrequires = ["x"]\n\n[project]\nname = "P"\nversion = "2.4.0"\n\n[tool.x]\nversion = "9"\n'
CHANGELOG = """# Changelog

Intro text.

## 2.4.0 - 2026-01-02

Result of something.

### Added

- A thing.

## 2.3.10 - 2026-01-01

- Older.

## 2.3.1 - 2025-12-31
"""


def test_version_is_read_from_the_project_table():
    assert rn.project_version(PYPROJECT) == "2.4.0"


def test_missing_version_line_is_an_error():
    with pytest.raises(ValueError, match="no version line"):
        rn.project_version("[project]\nname = 'P'\n\n[tool.x]\nversion = \"9\"\n")


def test_section_of_the_newest_version():
    assert rn.changelog_section(CHANGELOG, "2.4.0") == "Result of something.\n\n### Added\n\n- A thing."


def test_section_stops_at_the_next_version():
    assert rn.changelog_section(CHANGELOG, "2.3.10") == "- Older."


def test_a_version_is_not_mistaken_for_a_longer_one():
    """2.3.1 must not find the section of 2.3.10."""
    with pytest.raises(ValueError, match="section for version 2.3.1 in CHANGELOG.md is empty"):
        rn.changelog_section(CHANGELOG, "2.3.1")


def test_unknown_version_is_an_error():
    with pytest.raises(ValueError, match="no section for version 9.9.9"):
        rn.changelog_section(CHANGELOG, "9.9.9")


@pytest.mark.critical
def test_tag_must_equal_the_project_version():
    assert rn.release_notes("2.4.0", PYPROJECT, CHANGELOG).startswith("Result of something.")
    with pytest.raises(ValueError, match="the tag is 2.3.10, but pyproject.toml says version 2.4.0"):
        rn.release_notes("2.3.10", PYPROJECT, CHANGELOG)


@pytest.mark.integration
def test_the_repo_itself_has_notes_for_its_current_version(capsys):
    """The real pyproject.toml and CHANGELOG.md: the current version has a section."""
    version = rn.project_version((rn.REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert rn.main(["release_notes.py", version]) == 0
    assert capsys.readouterr().out.strip()
    assert rn.main(["release_notes.py", "0.0.0"]) == 1
    assert rn.main(["release_notes.py"]) == 2
