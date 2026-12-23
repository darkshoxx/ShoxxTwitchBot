"""sync_bingo_labels.py: copying the bingo squares from the bingobaker page into bingo-labels.txt.

The bingobaker page and the overlay server are outside services: both are replaced here.
"""
import urllib.request

import pytest

from shoxx_twitch_bot.tools import sync_bingo_labels as sync


def page(*items, list_id="word-list"):
    rows = "".join(f"<li>{item}</li>" for item in items)
    return f'<html><body><ul><li>menu entry</li></ul><ol id="{list_id}">{rows}</ol><li>footer</li></body></html>'


def full_page(count=24):
    return page(*[f"Square {i:02d}" for i in range(count)])


class FakeUrlResponse:
    def __init__(self, body=b""):
        self.body = body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self):
        return self.body


@pytest.fixture
def cli(monkeypatch, tmp_path):
    """Runs the script's main() with the given command line, labels file in a temp folder."""
    out = tmp_path / "bingo-labels.txt"
    reloads = []
    monkeypatch.setattr(sync, "ping_reload", lambda: reloads.append(True))

    def run_main(*args):
        monkeypatch.setattr(sync.sys, "argv", ["sync_bingo_labels.py", "--out", str(out), *args])
        return sync.main()

    run_main.out = out
    run_main.reloads = reloads
    run_main.tmp = tmp_path
    return run_main


def saved_page(cli, text):
    path = cli.tmp / "page.html"
    path.write_text(text, encoding="utf-8")
    return str(path)


# ── reading the page ──────────────────────────────────────────────────────────
def test_labels_come_only_from_the_word_list():
    assert sync.extract_labels(page("Beta", "alpha")) == ["alpha", "Beta"]
    assert sync.extract_labels(page("Beta", "alpha", list_id="other")) == []


def test_labels_are_cleaned_sorted_and_unique():
    labels = sync.extract_labels(page("  two\n  words ", "Zeta", "apple", "Zeta", "Tom &amp; Jerry"))
    assert labels == ["apple", "Tom & Jerry", "two words", "Zeta"]


def test_image_squares_use_their_alt_text(capsys):
    labels = sync.extract_labels(page('<img src="a.png" alt="Picture square">', '<img src="b.png">', "<b>Bold</b> text"))
    assert labels == ["Bold text", "Picture square"]
    assert "skipped 1 square(s) with no text" in capsys.readouterr().out


# ── files ─────────────────────────────────────────────────────────────────────
def test_read_existing(tmp_path):
    path = tmp_path / "labels.txt"
    assert sync.read_existing(path) == []
    path.write_text("one\n\n  two  \n", encoding="utf-8")
    assert sync.read_existing(path) == ["one", "two"]


def test_write_atomic_creates_folders_and_leaves_no_temp_file(tmp_path):
    path = tmp_path / "new" / "labels.txt"
    sync.write_atomic(path, ["one", "twö"])
    assert path.read_bytes() == "one\ntwö\n".encode("utf-8")
    assert [p.name for p in path.parent.iterdir()] == ["labels.txt"]


# ── the two outside calls ─────────────────────────────────────────────────────
def test_fetch_downloads_the_page_like_a_browser(monkeypatch):
    seen = {}

    def fake_urlopen(request, timeout):
        seen["url"], seen["agent"], seen["timeout"] = request.full_url, request.get_header("User-agent"), timeout
        return FakeUrlResponse("<p>päge</p>".encode("utf-8"))

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    assert sync.fetch("https://example.test/words") == "<p>päge</p>"
    assert seen == {"url": "https://example.test/words", "agent": sync.USER_AGENT, "timeout": 20}


def test_ping_reload_posts_to_the_overlay_server(monkeypatch, capsys):
    seen = []

    def fake_urlopen(request, timeout):
        seen.append((request.full_url, request.get_method()))
        return FakeUrlResponse()

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    sync.ping_reload()
    assert seen == [("http://localhost:3000/bingo/reload", "POST")]
    assert "overlay server reloaded its labels" in capsys.readouterr().out


def test_ping_reload_survives_a_server_that_is_down(monkeypatch, capsys):
    def refused(request, timeout):
        raise ConnectionRefusedError

    monkeypatch.setattr(urllib.request, "urlopen", refused)
    sync.ping_reload()                    # must not raise
    assert "overlay server not reachable" in capsys.readouterr().out


# ── the whole script ──────────────────────────────────────────────────────────
integration = pytest.mark.integration


@integration
@pytest.mark.critical
def test_run_writes_the_labels_and_reloads_the_server(cli, capsys):
    assert cli("--file", saved_page(cli, full_page())) == 0
    assert cli.out.read_text(encoding="utf-8").splitlines() == [f"Square {i:02d}" for i in range(24)]
    assert cli.reloads == [True]
    assert not cli.out.with_name("bingo-labels.txt.bak").exists()      # nothing to back up the first time
    assert "24 labels on bingobaker, 0 in bingo-labels.txt" in capsys.readouterr().out


@integration
@pytest.mark.critical
def test_run_refuses_a_page_with_too_few_labels(cli, capsys):
    cli.out.write_text("keep me\n", encoding="utf-8")
    assert cli("--file", saved_page(cli, full_page(23))) == 1
    assert cli.out.read_text(encoding="utf-8") == "keep me\n"
    assert cli.reloads == []
    assert "only found 23 labels" in capsys.readouterr().out


@integration
def test_run_backs_up_the_old_file_and_shows_the_difference(cli, capsys):
    old = [f"Square {i:02d}" for i in range(23)] + ["Old square"]
    cli.out.write_text("\n".join(old) + "\n", encoding="utf-8")
    assert cli("--file", saved_page(cli, full_page()), "--no-reload") == 0
    assert cli.out.with_name("bingo-labels.txt.bak").read_text(encoding="utf-8").splitlines() == old
    assert "Old square" not in cli.out.read_text(encoding="utf-8")
    assert cli.reloads == []
    output = capsys.readouterr().out
    assert "  + Square 23" in output and "  - Old square" in output


@integration
def test_run_with_nothing_new_writes_nothing(cli, capsys):
    cli.out.write_text("\n".join(f"Square {i:02d}" for i in range(24)) + "\n", encoding="utf-8")
    before = cli.out.stat().st_mtime_ns
    assert cli("--file", saved_page(cli, full_page())) == 0
    assert cli.out.stat().st_mtime_ns == before
    assert cli.reloads == []
    assert "already up to date" in capsys.readouterr().out


@integration
def test_dry_run_writes_nothing(cli, capsys):
    assert cli("--file", saved_page(cli, full_page()), "--dry-run") == 0
    assert not cli.out.exists()
    assert cli.reloads == []
    assert "dry run: nothing written" in capsys.readouterr().out


@integration
def test_run_downloads_the_page_when_no_file_is_given(cli, monkeypatch):
    asked = []

    def fake_fetch(url):
        asked.append(url)
        return full_page()

    monkeypatch.setattr(sync, "fetch", fake_fetch)
    assert cli("--url", "https://example.test/words", "--no-reload") == 0
    assert asked == ["https://example.test/words"]
    assert cli.out.exists()


@integration
def test_run_reports_a_page_that_cannot_be_loaded(cli, monkeypatch, capsys):
    def offline(url):
        raise OSError("no internet")

    monkeypatch.setattr(sync, "fetch", offline)
    assert cli() == 1
    assert not cli.out.exists()
    assert "error: could not load the page: no internet" in capsys.readouterr().out
