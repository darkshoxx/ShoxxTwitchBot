#!/usr/bin/env python3
"""
sync_bingo_labels.py

Makes the bingobaker call-list page the single source of truth for the bingo
squares: downloads it, extracts the labels and overwrites bingo-labels.txt.
Python standard library only.

Usage:
  python -m shoxx_twitch_bot.tools.sync_bingo_labels                  fetch, write, tell the running server to reload
  python -m shoxx_twitch_bot.tools.sync_bingo_labels --dry-run        show what would change, write nothing
  python -m shoxx_twitch_bot.tools.sync_bingo_labels --file list.html parse a saved copy of the page instead of fetching
  python -m shoxx_twitch_bot.tools.sync_bingo_labels --no-reload      don't ping the overlay server afterwards
"""

import argparse
import os
import re
import shutil
import sys
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

from shoxx_twitch_bot.paths import DATA_DIR

DEFAULT_URL = "https://bingobaker.com/words/10908228"
DEFAULT_OUT = DATA_DIR / "bingo-labels.txt"
RELOAD_URL = "http://localhost:3000/bingo/reload"
MIN_LABELS = 24  # a 5x5 card needs 24 squares + the FREE centre
USER_AGENT = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")


class WordListParser(HTMLParser):
    """Collects the text of every <li> inside <ol id="word-list">."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.in_list = False
        self.in_item = False
        self.buf = []
        self.items = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "ol" and a.get("id") == "word-list":
            self.in_list = True
        elif self.in_list and tag == "li":
            self.in_item, self.buf = True, []
        elif self.in_item and tag == "img":
            self.buf.append(a.get("alt") or "")   # image squares: fall back to alt text

    def handle_endtag(self, tag):
        if tag == "ol" and self.in_list:
            self.in_list = False
        elif tag == "li" and self.in_item:
            self.items.append(re.sub(r"\s+", " ", "".join(self.buf)).strip())
            self.in_item = False

    def handle_data(self, data):
        if self.in_item:
            self.buf.append(data)


def fetch(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "text/html"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read().decode("utf-8", errors="replace")


def extract_labels(page: str) -> list[str]:
    parser = WordListParser()
    parser.feed(page)
    empty = sum(1 for i in parser.items if not i)
    if empty:
        print(f"warning: skipped {empty} square(s) with no text (image-only?)")
    seen, labels = set(), []
    for item in parser.items:
        if item and item not in seen:
            seen.add(item)
            labels.append(item)
    # Stable order so the plugboard grid doesn't reshuffle (bingobaker's call list is random every load).
    return sorted(labels, key=str.lower)


def read_existing(path: Path) -> list[str]:
    if not path.exists():
        return []
    return [line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def write_atomic(path: Path, labels: list[str]):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(labels) + "\n")
    os.replace(tmp, path)


def ping_reload():
    try:
        req = urllib.request.Request(RELOAD_URL, data=b"", method="POST")
        urllib.request.urlopen(req, timeout=3).read()
        print("overlay server reloaded its labels")
    except Exception:
        print("overlay server not reachable - press 'Reload Labels' in the plugboard (or restart it) to pick up the change")


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    ap = argparse.ArgumentParser(description="Sync bingo-labels.txt from the bingobaker call-list page")
    ap.add_argument("--url", default=DEFAULT_URL, help="bingobaker /words/<id> page")
    ap.add_argument("--file", type=Path, help="parse this saved HTML file instead of fetching")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT, help="labels file to overwrite")
    ap.add_argument("--dry-run", action="store_true", help="show the diff but don't write")
    ap.add_argument("--no-reload", action="store_true", help="don't ping the overlay server afterwards")
    args = ap.parse_args()

    try:
        page = args.file.read_text(encoding="utf-8") if args.file else fetch(args.url)
    except Exception as exc:
        print(f"error: could not load the page: {exc}")
        return 1

    labels = extract_labels(page)
    if len(labels) < MIN_LABELS:
        print(f"error: only found {len(labels)} labels (need at least {MIN_LABELS}). "
              f"The page layout may have changed. {args.out.name} was NOT touched.")
        return 1

    old = read_existing(args.out)
    added = [label for label in labels if label not in set(old)]
    removed = [label for label in old if label not in set(labels)]
    print(f"{len(labels)} labels on bingobaker, {len(old)} in {args.out.name}")
    for label in added:
        print(f"  + {label}")
    for label in removed:
        print(f"  - {label}")
    if old == labels:
        print("already up to date, nothing written")
        return 0

    if args.dry_run:
        print("dry run: nothing written")
        return 0

    if args.out.exists() and (added or removed or old != labels):
        shutil.copy2(args.out, args.out.with_name(args.out.name + ".bak"))
    write_atomic(args.out, labels)
    print(f"wrote {args.out}")

    if not args.no_reload:
        ping_reload()
    return 0


if __name__ == "__main__":
    sys.exit(main())
