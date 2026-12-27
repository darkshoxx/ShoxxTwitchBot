"""Text for a release on GitHub: the section of CHANGELOG.md that belongs to one version.

Used by .github/workflows/release.yml when a version tag is pushed:

    python .github/scripts/release_notes.py 1.3.1 > notes.md

It stops with an error, and so stops the release, if the tag is not the version in
pyproject.toml, or if CHANGELOG.md has no section for it.
"""
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def project_version(pyproject_text: str) -> str:
    """The version line of the [project] table."""
    project = pyproject_text.split("[project]", 1)[1].split("\n[", 1)[0]
    match = re.search(r'^version\s*=\s*"([^"]+)"', project, flags=re.MULTILINE)
    if not match:
        raise ValueError("pyproject.toml has no version line in [project]")
    return match.group(1)


def changelog_section(changelog_text: str, version: str) -> str:
    """Everything under the heading '## <version> - <date>', up to the next version's heading."""
    lines = changelog_text.splitlines()
    heading = re.compile(r"^## " + re.escape(version) + r"(\s|$)")
    for start, line in enumerate(lines):
        if heading.match(line):
            break
    else:
        raise ValueError(f"CHANGELOG.md has no section for version {version}")
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
    section = "\n".join(lines[start + 1:end]).strip()
    if not section:
        raise ValueError(f"the section for version {version} in CHANGELOG.md is empty")
    return section


def release_notes(tag: str, pyproject_text: str, changelog_text: str) -> str:
    version = project_version(pyproject_text)
    if tag != version:
        raise ValueError(f"the tag is {tag}, but pyproject.toml says version {version}")
    return changelog_section(changelog_text, version)


def main(argv: list) -> int:
    if len(argv) != 2:
        print("usage: release_notes.py <tag>", file=sys.stderr)
        return 2
    try:
        notes = release_notes(argv[1],
                              (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"),
                              (REPO_ROOT / "CHANGELOG.md").read_text(encoding="utf-8"))
    except ValueError as problem:
        print(f"No release: {problem}.", file=sys.stderr)
        return 1
    sys.stdout.reconfigure(encoding="utf-8")
    print(notes)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
