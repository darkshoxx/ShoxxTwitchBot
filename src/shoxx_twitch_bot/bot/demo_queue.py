"""
demo_queue.py
Manages the two-tier demo queue for darkshoxx stream.
Single source of truth for queue logic and execution.
"""
import asyncio
import datetime
import html
import json
import logging
import os
import re
import zoneinfo
from pathlib import Path
from typing import Optional
import urllib.parse
import webbrowser

import aiohttp

# DEMOS_PATH: folder with the day's demo shortcuts (files_writer.py builds files.txt from it).
from shoxx_twitch_bot.paths import DATA_DIR, DEMOS_PATH

logger = logging.getLogger(__name__)

QUEUE_FILE  = os.path.join(DATA_DIR, "current-queue.json")
DONE_FILE   = os.path.join(DATA_DIR, "done.txt")
LABELS_FILE = os.path.join(DATA_DIR, "files.txt")

REMOVE_PLAYED_SHORTCUTS = True   # !next deletes the shortcut of the demo that just finished
LAUNCH_NEXT_SHORTCUT    = True   # !next launches the shortcut of the demo that is now on top

BINGO_URL          = "https://bingobaker.com#6ab178cff57bd77c"
OWNER              = "darkshoxx"
BRITISH_TZ         = zoneinfo.ZoneInfo("Europe/London")
SERVER             = "http://localhost:3000"

_queue: list         = []
_fuzzy_pending: Optional[dict] = None

# ── Persistence & Initialization ──────────────────────────────────────────────


def _save():
    with open(QUEUE_FILE, "w", encoding="utf-8") as f:
        json.dump(_queue, f, indent=2, ensure_ascii=False)


def _load_usual_labels() -> list[str]:
    if not os.path.exists(LABELS_FILE):
        return []
    with open(LABELS_FILE, encoding="utf-8") as f:
        return [line.strip() for line in f if line.strip()]


def _rebuild_usuals():
    subs = [e for e in _queue if e["type"] == "submission"]
    usuals = _load_usual_labels()
    _queue.clear()
    _queue.extend(subs)
    for label in usuals:
        _queue.append({"type": "usual", "game": label})
    _save()


def load_queue():
    global _queue
    if os.path.exists(QUEUE_FILE):
        with open(QUEUE_FILE, encoding="utf-8") as f:
            try:
                _queue = json.load(f)
            except Exception as exc:
                logger.error(f"The queue file {QUEUE_FILE} cannot be read; starting with an empty queue: {exc!r}")
                _queue = []
    else:
        _queue = []
    # Valid JSON is not enough: it must be a list of entries (for example after a manual edit).
    if not (isinstance(_queue, list)
            and all(isinstance(entry, dict) and "type" in entry for entry in _queue)):
        logger.error(f"The queue file {QUEUE_FILE} does not hold a list of entries; starting with an empty queue.")
        _queue = []
    _rebuild_usuals()
    logger.info(f"Queue loaded: {len(_queue)} entries.")


def _remove_usual_label(label: str):
    if not os.path.exists(LABELS_FILE):
        return
    with open(LABELS_FILE, "r", encoding="utf-8") as f:
        lines = f.readlines()
    new_lines = []
    removed = False
    for line in lines:
        if not removed and line.strip() == label:
            removed = True
        else:
            new_lines.append(line)
    with open(LABELS_FILE, "w", encoding="utf-8") as f:
        f.writelines(new_lines)

# ── Queue Ordering ────────────────────────────────────────────────────────────


def _sort_queue():
    subs    = [e for e in _queue if e["type"] == "submission"]
    usuals  = [e for e in _queue if e["type"] == "usual"]

    weightless = [e for e in subs if not e["weight"]]
    weighted   = [e for e in subs if e["weight"]]

    seen_order = {}
    for i, e in enumerate(weightless):
        u = e["user"].lower()
        if u not in seen_order:
            seen_order[u] = i

    weighted.sort(key=lambda e: (
        seen_order.get(e["user"].lower(), 999999),
        e["submitted_at"]
    ))

    _queue.clear()
    _queue.extend(weightless)
    _queue.extend(weighted)
    _queue.extend(usuals)
    _save()


def _promote_if_needed(user_lower: str):
    for e in _queue:
        if e["type"] == "submission" and e["user"].lower() == user_lower and e["weight"]:
            e["weight"] = False
            break
    _sort_queue()


def _log_done(entry: dict):
    now = datetime.datetime.now(tz=BRITISH_TZ)
    dt  = now.strftime("%Y-%m-%d %H:%M")
    if entry["type"] == "usual":
        label  = entry["game"]
        prefix = "U"
    else:
        game   = entry.get("game")
        label  = f"{entry['user']} - {game}" if game else entry["user"]
        prefix = "S"
    line = f"{prefix} {dt} {label}\n"
    with open(DONE_FILE, "a", encoding="utf-8") as f:
        f.write(line)

# ── Public Accessors ──────────────────────────────────────────────────────────


async def queue_is_open() -> bool:
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(f"{SERVER}/layout", timeout=aiohttp.ClientTimeout(total=1)) as r:
                data = await r.json()
                return data.get("queue_open", False)
    except Exception as exc:
        logger.warning(f"Could not ask the overlay server whether the queue is open; treating it as closed: {exc!r}")
        return False


def top_entry() -> Optional[dict]:
    return _queue[0] if _queue else None


def second_entry() -> Optional[dict]:
    return _queue[1] if len(_queue) > 1 else None


def _format_entry(e: dict) -> str:
    if e["type"] == "usual":
        return f"[Usual] {e['game']}"
    game = e.get("game")
    label = f"{e['user']} - {game}" if game else e["user"]
    tag = "[Weighted]" if e["weight"] else "[Submission]"
    return f"{tag} {label}"


def user_submissions(user_lower: str) -> list[dict]:
    return [e for e in _queue if e["type"] == "submission" and e["user"].lower() == user_lower]

# ── Commands Execution Logic ──────────────────────────────────────────────────


async def cmd_enter(msg, twitch=None) -> str:
    """!enter puts the viewer into the queue under their own name.
    !enter <game name> names the viewer's submission that has no game name yet;
    without such a submission it makes a new one that has the name from the start."""
    if not await queue_is_open():
        return "The queue is currently closed."

    user  = msg.user.name
    lower = user.lower()
    parts = msg.text.strip().split(maxsplit=1)
    name  = parts[1].strip() if len(parts) > 1 else None
    subs  = user_submissions(lower)
    unnamed = next((entry for entry in subs if entry.get("game") is None), None)

    if unnamed is not None:
        if not name:
            return f"@{user} You're already in the queue as '{user}'. To name your game, type !enter <game name>."
        unnamed["game"] = name
        _save()
        logger.info(f"Queue: {user} named their submission '{name}'.")
        return f"@{user} Submission recorded: {name}"

    has_weightless = any(not entry["weight"] for entry in subs)
    _queue.append({
        "type":         "submission",
        "user":         user,
        "game":         name,
        "weight":       has_weightless,
        "submitted_at": datetime.datetime.utcnow().isoformat(),
    })
    _sort_queue()
    logger.info(f"Queue: {user} entered" + (f" with '{name}'." if name else " without a game name."))

    if name:
        return f"@{user} Submission recorded: {name}"
    return f"@{user} You're in the queue as '{user}'. To name your game, type !enter <game name>."


def cmd_leave(msg) -> str:
    user  = msg.user.name
    lower = user.lower()

    subs = user_submissions(lower)
    if not subs:
        return f"@{user} You're not in the queue."

    _queue[:] = [e for e in _queue if not (e["type"] == "submission" and e["user"].lower() == lower)]
    _save()
    logger.info(f"Queue: {user} left ({len(subs)} submissions removed).")
    return f"@{user} Removed all your submissions from the queue."


def cmd_current() -> str:
    e = top_entry()
    return f"Current: {_format_entry(e)}" if e else "The queue is empty."


def cmd_peek() -> str:
    e = second_entry()
    return f"Next up: {_format_entry(e)}" if e else "Nothing next in the queue."


def get_top_game_name() -> Optional[str]:
    """Helper to extract the game name from the top queue entry regardless of type."""
    top = top_entry()
    if not top:
        return None
    if top["type"] == "usual":
        return top.get("game")
    elif top["type"] == "submission":
        return top.get("game")  # None if user hasn't named it yet
    return None


async def _get_category_viewers(twitch, game_id: str) -> int:
    total = 0
    pages = 0
    async for stream in twitch.get_streams(game_id=game_id):
        total += stream.viewer_count
        pages += 1
        if pages >= 500:
            break
    return total


async def _apply_category(twitch, broadcaster_id: str, cat) -> str:
    if twitch and broadcaster_id:
        await twitch.modify_channel_information(broadcaster_id=broadcaster_id, game_id=cat.id)
        viewer_count = await _get_category_viewers(twitch, cat.id)

        # Use Twitch search URL — works for any game name regardless of special characters
        search_url = f"https://www.twitch.tv/search?term={urllib.parse.quote(cat.name)}&type=games"
        webbrowser.open(search_url)

        return f"Category set to '{cat.name}'. Currently {viewer_count:,} viewers across all live streams."

    return f"Category set to '{cat.name}'."


async def _set_twitch_category(twitch, broadcaster_id: str, game_name: str) -> str:
    global _fuzzy_pending
    if not twitch or not broadcaster_id:
        return f"Category target: '{game_name}'"

    clean_name = html.unescape(game_name)
    results = []
    async for cat in twitch.search_categories(query=clean_name):
        results.append(cat)
        if len(results) >= 10:
            break

    exact = next((c for c in results if c.name.lower() == clean_name.lower()), None)
    if exact:
        return await _apply_category(twitch, broadcaster_id, exact)

    if results and clean_name.lower() != "games + demos":
        _fuzzy_pending = {
            "candidates":     results,
            "game":           game_name,
            "twitch":         twitch,
            "broadcaster_id": broadcaster_id,
        }
        lines = [f"{i+1}. {c.name}" for i, c in enumerate(results)]
        return f"No exact match for '{clean_name}'. Candidates: " + " | ".join(lines) + " — reply with a number or 'no'."

    # Fallback: Perform a live search for "Games + Demos" category
    async for cat in twitch.search_categories(query="Games + Demos"):
        if cat.name.lower() == "games + demos":
            await twitch.modify_channel_information(broadcaster_id=broadcaster_id, game_id=cat.id)
            return f"No category found for '{clean_name}'. Category set to 'Games + Demos'."

    return f"Failed to set category for '{clean_name}'."


async def handle_fuzzy_reply(msg, twitch, broadcaster_id: str) -> Optional[str]:
    """Chat path: only the owner can answer a pending category choice."""
    if msg.user.name.lower() != OWNER.lower():
        return None
    return await resolve_fuzzy_answer(msg.text, twitch, broadcaster_id)


async def resolve_fuzzy_answer(text: str, twitch, broadcaster_id: str) -> Optional[str]:
    """Answer a pending category choice with 'no' or a candidate number.
    Shared by the chat path above and by the HTTP shortcuts (Stream Deck / dashboard),
    which reach the bot through main.py's execute_queue_action.
    Returns None if nothing is pending or the answer isn't understood."""
    global _fuzzy_pending
    if _fuzzy_pending is None:
        return None

    text = text.strip().lower()

    if text == "no":
        _fuzzy_pending = None
        # Dynamic fallback search for Games + Demos
        async for cat in twitch.search_categories(query="Games + Demos"):
            if cat.name.lower() == "games + demos":
                await twitch.modify_channel_information(broadcaster_id=broadcaster_id, game_id=cat.id)
                return "Category set to Games + Demos."
        return "Category set fallback failed."

    try:
        idx = int(text) - 1
        candidates = _fuzzy_pending["candidates"]
        if 0 <= idx < len(candidates):
            cat = candidates[idx]
            _fuzzy_pending = None
            return await _apply_category(twitch, broadcaster_id, cat)
        else:
            return f"Pick a number between 1 and {len(candidates)}, or 'no'."
    except ValueError:
        return None


async def cmd_set(twitch, broadcaster_id: str, custom_game: Optional[str] = None) -> str:
    """
    Sets the Twitch category.
    - If custom_game is provided (e.g. !set blue prince), sets to 'blue prince'.
    - If custom_game is None, sets to the top entry of the queue.
    """
    if custom_game:
        target_game = custom_game
    else:
        target_game = get_top_game_name()
        if not target_game:
            return "Cannot set category: Top of queue has no game name associated."

    return await _set_twitch_category(twitch, broadcaster_id, target_game)

# ── Demo shortcuts (the files in DEMOS_PATH) ──────────────────────────────────


def _label_from_filename(stem: str) -> str:
    """Same transformation as files_writer.py, so a queue label maps back to its shortcut.
    Keep the two in sync: drop the word 'Demo', collapse whitespace, strip."""
    name = re.sub(r'\bDemo\b', '', stem, flags=re.IGNORECASE)
    return re.sub(r'\s+', ' ', name).strip()


def _find_shortcut(label: str) -> Optional[Path]:
    """The shortcut file in DEMOS_PATH whose label equals `label` (oldest first, like the writer)."""
    if not DEMOS_PATH.is_dir():
        return None
    files = sorted((f for f in DEMOS_PATH.iterdir() if f.is_file()), key=lambda f: f.stat().st_ctime)
    wanted = {label, html.unescape(label)}
    for f in files:
        if _label_from_filename(f.stem) in wanted:
            return f
    wanted_cf = {w.casefold() for w in wanted}
    for f in files:
        if _label_from_filename(f.stem).casefold() in wanted_cf:
            return f
    return None


def _remove_shortcut(entry: dict) -> str:
    """Delete the shortcut of a demo that just finished, so re-running files_writer.py doesn't bring it back."""
    if not REMOVE_PLAYED_SHORTCUTS or entry["type"] != "usual":
        return ""
    path = _find_shortcut(entry["game"])
    if path is None:
        return f"No shortcut found to remove for '{entry['game']}'."
    try:
        path.unlink()
        return f"Removed shortcut '{path.name}'."
    except OSError as exc:
        return f"Could not remove shortcut '{path.name}': {exc}"


async def _launch_shortcut(entry: dict) -> str:
    """Open the shortcut of the demo that is now active (same as double-clicking it)."""
    if not LAUNCH_NEXT_SHORTCUT or entry["type"] != "usual":
        return ""
    path = _find_shortcut(entry["game"])
    if path is None:
        return f"No shortcut found to launch for '{entry['game']}'."
    try:
        await asyncio.to_thread(os.startfile, str(path))
        return f"Launched '{path.name}'."
    except (AttributeError, OSError) as exc:   # AttributeError: not on Windows
        return f"Could not launch '{path.name}': {exc}"


async def cmd_next(twitch, broadcaster_id: str) -> str:
    global _fuzzy_pending
    if not _queue:
        return "The queue is empty."

    entry = _queue.pop(0)
    _log_done(entry)
    logger.info(f"Queue: done with {_format_entry(entry)}; {len(_queue)} entries left.")

    notes = []
    if entry["type"] == "usual":
        _remove_usual_label(entry["game"])
        _save()
        notes.append(_remove_shortcut(entry))
    else:
        user_lower = entry["user"].lower()
        if not entry["weight"]:
            _promote_if_needed(user_lower)
        else:
            _sort_queue()

    _save()
    done_label = _format_entry(entry)

    new_top = _queue[0] if _queue else None
    if new_top is None:
        return " ".join(p for p in [f"Done: {done_label}. Queue is now empty.", *notes] if p)

    # Automatically set category whenever top updates
    cat_result = await cmd_set(twitch, broadcaster_id)

    # Launch last, so the game window ends up in front of the browser tab opened by the category change
    notes.append(await _launch_shortcut(new_top))
    return " ".join(p for p in [f"Done: {done_label}.", cat_result, *notes] if p)


async def cmd_start(twitch, broadcaster_id: str) -> str:
    """Start the entry at the top of the queue: what !next does for the entry it moves to,
    without finishing anything. The queue and the shortcuts stay as they are."""
    top = top_entry()
    if top is None:
        return "The queue is empty."
    logger.info(f"Queue: starting {_format_entry(top)}.")
    cat_result = await cmd_set(twitch, broadcaster_id)
    # Launch last, as in cmd_next, so the game window ends up in front of the browser tab
    launch_note = await _launch_shortcut(top)
    return " ".join(p for p in [f"Starting: {_format_entry(top)}.", cat_result, launch_note] if p)


async def _post_to_server(path: str):
    """POST to the overlay server. A server that is down or slow is not an error for the caller."""
    try:
        async with aiohttp.ClientSession() as session:
            await session.post(f"{SERVER}{path}", timeout=aiohttp.ClientTimeout(total=1))
    except Exception as exc:
        logger.warning(f"The overlay server was not told ({path}): {exc!r}")


async def cmd_open() -> str:
    await _post_to_server("/queue/open")
    logger.info("Queue: opened.")
    return "Queue is now open! Use !enter to join."


async def cmd_close() -> str:
    await _post_to_server("/queue/close")
    logger.info("Queue: closed.")
    return "Queue is now closed."


def cmd_bingo() -> str:
    return f"Generate your bingo card here: {BINGO_URL}"


def cmd_reload_labels() -> str:
    _rebuild_usuals()  # This reconstructs usuals and calls _save() internally
    usual_count = sum(1 for e in _queue if e["type"] == "usual")
    total_count = len(_queue)
    return f"Reloaded labels from files.txt. ({usual_count} usual demos, {total_count} total in queue)."


# Auto-initialize state when module loading finishes
load_queue()
