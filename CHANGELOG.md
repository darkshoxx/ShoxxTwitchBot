# Changelog

All notable changes to this project are listed here, newest first.
The version number lives in `pyproject.toml`. The `package.json` files in `stream-overlay/` and `stream-overlay/public/tranisitions/` follow it.

## 1.0.0 - 2026-12-18

First numbered version. Result of code review task 1 (security and versioning).

### Security

- Overlay server: requests from the streaming PC work as before. Any other device is refused unless it has the shared key from the environment variable `OVERLAY_KEY`. A device with the key reaches only the bingo pages, the `/bingo/*` routes, the files those pages load, and the WebSocket.
- Overlay server: requests and WebSocket connections that come from a web page other than the server's own pages are refused.
- Overlay pages: event values (alert label, title and text, chat initials) are escaped before they are shown. The escape helpers now also escape quotation marks.
- Bot: an emote id is only used if it consists of letters, digits and underscores. Otherwise the emote is shown as plain text.

### Changed

- `/queue/next`, `/queue/no`, `/queue/pick/<n>`, `/replay/check` and `/test/<type>` accept POST only. GET no longer works. Stream Deck buttons that used GET must be switched to POST.
- The project version is written in `pyproject.toml`. It is no longer derived from version control tags.

### Removed

- `setup.py` and `setup.cfg`. Their metadata moved to `pyproject.toml`.
- Runtime data files are no longer meant to be tracked: `current_queue.json` (both copies), `done.txt`, `files.txt` and `*.bak` are in `.gitignore`.
