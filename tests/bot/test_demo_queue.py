"""demo_queue.py: the two-tier demo queue (viewer submissions first, then the usual demos)."""
import json
import re

import pytest

from shoxx_twitch_bot.bot import demo_queue as dq
from support import FakeCategory, FakeMessage, FakeStream, FakeTwitch, run

GAMES_AND_DEMOS = FakeCategory("2634", "Games + Demos")


def sub(user, game=None, weight=False, at="2026-01-01T10:00:00"):
    return {"type": "submission", "user": user, "game": game, "weight": weight, "submitted_at": at}


def usual(game):
    return {"type": "usual", "game": game}


def set_queue(*entries):
    dq._queue[:] = list(entries)


def saved_queue(isolated):
    return json.loads((isolated.tmp / "current-queue.json").read_text(encoding="utf-8"))


def write_labels(isolated, *labels):
    (isolated.tmp / "files.txt").write_text("".join(label + "\n" for label in labels), encoding="utf-8")


def labels_on_disk(isolated):
    return (isolated.tmp / "files.txt").read_text(encoding="utf-8").split("\n")[:-1]


# ── loading and saving ────────────────────────────────────────────────────────
def test_load_without_any_file_gives_an_empty_queue(isolated):
    dq.load_queue()
    assert dq._queue == []
    assert saved_queue(isolated) == []


@pytest.mark.critical
def test_load_keeps_submissions_and_rebuilds_usuals_from_the_label_file(isolated):
    stored = [sub("alice", "Game A"), usual("Stale Demo")]
    (isolated.tmp / "current-queue.json").write_text(json.dumps(stored), encoding="utf-8")
    write_labels(isolated, "Demo One", "", "  Demo Two  ")
    dq.load_queue()
    assert dq._queue == [sub("alice", "Game A"), usual("Demo One"), usual("Demo Two")]
    assert saved_queue(isolated) == dq._queue


def errors_and_warnings(caplog):
    return [(record.levelname, record.getMessage()) for record in caplog.records if record.levelno >= 30]


def test_load_with_a_broken_file_starts_empty(isolated, caplog):
    (isolated.tmp / "current-queue.json").write_text("{not json", encoding="utf-8")
    dq.load_queue()
    assert dq._queue == []
    ((level, text),) = errors_and_warnings(caplog)          # and it is no longer silent
    assert level == "ERROR" and "cannot be read; starting with an empty queue" in text


@pytest.mark.parametrize("content", ['{"oops": 1}', '"text"', "5", "[1, 2]", '[{"game": "no type"}]', "null"])
def test_load_with_valid_json_that_is_not_a_queue_starts_empty(isolated, content):
    """Was known bug KB10: such a file (for example after a manual edit) raised an error at start."""
    (isolated.tmp / "current-queue.json").write_text(content, encoding="utf-8")
    write_labels(isolated, "Demo One")
    dq.load_queue()
    assert dq._queue == [usual("Demo One")]


def test_save_keeps_special_characters_readable(isolated):
    set_queue(usual("Pokémon ünïcode"))
    dq._save()
    assert "Pokémon ünïcode" in (isolated.tmp / "current-queue.json").read_text(encoding="utf-8")


def test_reload_labels_reports_the_counts(isolated):
    set_queue(sub("alice", "Game A"), usual("Old"))
    write_labels(isolated, "New 1", "New 2")
    assert dq.cmd_reload_labels() == "Reloaded labels from files.txt. (2 usual demos, 3 total in queue)."
    assert dq._queue[1:] == [usual("New 1"), usual("New 2")]


def test_remove_usual_label_removes_only_the_first_match(isolated):
    write_labels(isolated, "A", "B", "A")
    dq._remove_usual_label("A")
    assert labels_on_disk(isolated) == ["B", "A"]


def test_remove_usual_label_without_a_label_file(isolated):
    dq._remove_usual_label("A")          # must not raise
    assert not (isolated.tmp / "files.txt").exists()


# ── ordering ──────────────────────────────────────────────────────────────────
@pytest.mark.critical
def test_queue_order_first_submissions_then_extra_ones_then_usuals(isolated):
    set_queue(
        usual("Demo"),
        sub("bob", "B2", weight=True, at="2026-01-01T10:03:00"),
        sub("alice", "A2", weight=True, at="2026-01-01T10:05:00"),
        sub("alice", "A1", at="2026-01-01T10:00:00"),
        sub("bob", "B1", at="2026-01-01T10:01:00"),
    )
    dq._sort_queue()
    assert [e["game"] for e in dq._queue] == ["A1", "B1", "A2", "B2", "Demo"]
    assert saved_queue(isolated) == dq._queue


def test_extra_submissions_of_one_user_stay_in_time_order(isolated):
    set_queue(
        sub("alice", "late", weight=True, at="2026-01-01T12:00:00"),
        sub("alice", "early", weight=True, at="2026-01-01T11:00:00"),
    )
    dq._sort_queue()
    assert [e["game"] for e in dq._queue] == ["early", "late"]


def test_promote_turns_the_next_extra_submission_into_a_first_one(isolated):
    set_queue(sub("bob", "B1"), sub("alice", "A2", weight=True), sub("alice", "A3", weight=True, at="2026-01-01T11:00:00"))
    dq._promote_if_needed("alice")
    assert [(e["game"], e["weight"]) for e in dq._queue] == [("B1", False), ("A2", False), ("A3", True)]


# ── reading the queue ─────────────────────────────────────────────────────────
def test_top_and_second_entry():
    assert dq.top_entry() is None and dq.second_entry() is None
    set_queue(usual("One"))
    assert dq.top_entry() == usual("One") and dq.second_entry() is None
    set_queue(usual("One"), usual("Two"))
    assert dq.second_entry() == usual("Two")


@pytest.mark.parametrize("entry, text", [
    (usual("Demo"), "[Usual] Demo"),
    (sub("alice", "Game"), "[Submission] alice - Game"),
    (sub("alice"), "[Submission] alice"),
    (sub("alice", "Game", weight=True), "[Weighted] alice - Game"),
])
def test_format_entry(entry, text):
    assert dq._format_entry(entry) == text


def test_current_and_peek():
    assert dq.cmd_current() == "The queue is empty."
    assert dq.cmd_peek() == "Nothing next in the queue."
    set_queue(sub("alice", "Game"), usual("Demo"))
    assert dq.cmd_current() == "Current: [Submission] alice - Game"
    assert dq.cmd_peek() == "Next up: [Usual] Demo"


def test_user_submissions_ignores_capitals_and_usuals():
    set_queue(sub("Alice", "A"), sub("bob", "B"), usual("alice"))
    assert dq.user_submissions("alice") == [sub("Alice", "A")]


def test_top_game_name():
    assert dq.get_top_game_name() is None
    set_queue(usual("Demo"))
    assert dq.get_top_game_name() == "Demo"
    set_queue(sub("alice"))
    assert dq.get_top_game_name() is None
    set_queue(sub("alice", "Game"))
    assert dq.get_top_game_name() == "Game"
    set_queue({"type": "other", "game": "X"})
    assert dq.get_top_game_name() is None


def test_bingo_link():
    assert dq.cmd_bingo() == "Generate your bingo card here: https://bingobaker.com#6ab178cff57bd77c"


# ── talking to the overlay server ─────────────────────────────────────────────
def test_queue_is_open_asks_the_server(isolated):
    assert run(dq.queue_is_open()) is False
    isolated.http.layout = {"queue_open": True}
    assert run(dq.queue_is_open()) is True
    assert isolated.http.urls("GET") == ["http://localhost:3000/layout"] * 2


def test_queue_counts_as_closed_when_the_server_is_down(isolated, caplog):
    isolated.http.layout = {"queue_open": True}
    isolated.http.fail = True
    assert run(dq.queue_is_open()) is False
    ((level, text),) = errors_and_warnings(caplog)
    assert level == "WARNING" and "treating it as closed" in text


def test_open_and_close_tell_the_server(isolated, caplog):
    assert run(dq.cmd_open()) == "Queue is now open! Use !enter to join."
    assert run(dq.cmd_close()) == "Queue is now closed."
    assert isolated.http.urls("POST") == ["http://localhost:3000/queue/open", "http://localhost:3000/queue/close"]
    assert errors_and_warnings(caplog) == []
    assert [record.getMessage() for record in caplog.records if record.name.endswith("demo_queue")] == [
        "Queue: opened.", "Queue: closed."]


def test_open_with_the_server_down_is_logged(isolated, caplog):
    """The reply in chat stays the same; the log says that the overlay was not told."""
    isolated.http.fail = True
    assert run(dq.cmd_open()) == "Queue is now open! Use !enter to join."
    ((level, text),) = errors_and_warnings(caplog)
    assert level == "WARNING" and text.startswith("The overlay server was not told (/queue/open)")


def test_open_and_close_survive_a_server_that_is_down(isolated):
    isolated.http.fail = True
    assert run(dq.cmd_open()) == "Queue is now open! Use !enter to join."
    assert run(dq.cmd_close()) == "Queue is now closed."


# ── !enter and !leave ─────────────────────────────────────────────────────────
def test_enter_is_refused_while_the_queue_is_closed(isolated):
    msg = FakeMessage("!enter", user="alice")
    assert run(dq.cmd_enter(msg)) == "The queue is currently closed."
    assert dq._queue == [] and msg.replies == []


@pytest.mark.critical
def test_enter_then_naming_the_game(isolated):
    isolated.http.layout = {"queue_open": True}
    first = run(dq.cmd_enter(FakeMessage("!enter", user="Alice")))
    assert first == "@Alice You're in the queue as 'Alice'. To name your game, type !enter <game name>."
    assert [(e["user"], e["game"], e["weight"]) for e in dq._queue] == [("Alice", None, False)]
    assert saved_queue(isolated) == dq._queue

    second = run(dq.cmd_enter(FakeMessage("!ENTER   My Great Game ", user="alice")))
    assert second == "@alice Submission recorded: My Great Game"
    assert [(e["user"], e["game"], e["weight"]) for e in dq._queue] == [("Alice", "My Great Game", False)]
    assert saved_queue(isolated) == dq._queue


@pytest.mark.critical
def test_enter_with_the_game_name_in_one_message(isolated):
    isolated.http.layout = {"queue_open": True}
    msg = FakeMessage("!enter Blue Prince", user="alice")
    assert run(dq.cmd_enter(msg)) == "@alice Submission recorded: Blue Prince"
    assert [(e["user"], e["game"], e["weight"]) for e in dq._queue] == [("alice", "Blue Prince", False)]
    assert saved_queue(isolated) == dq._queue
    assert msg.replies == []                          # the caller sends the answer


def test_enter_again_without_a_name_repeats_the_hint(isolated):
    isolated.http.layout = {"queue_open": True}
    set_queue(sub("alice"))
    msg = FakeMessage("!enter", user="alice")
    assert run(dq.cmd_enter(msg)) == "@alice You're already in the queue as 'alice'. To name your game, type !enter <game name>."
    assert len(dq._queue) == 1


def test_other_messages_of_an_unnamed_viewer_are_not_taken_as_the_game_name(isolated):
    """Was the behaviour up to 1.1.2: the next message of the viewer became the game name."""
    isolated.http.layout = {"queue_open": True}
    run(dq.cmd_enter(FakeMessage("!enter", user="alice")))
    assert not hasattr(dq, "handle_potential_reply")
    assert [(e["user"], e["game"]) for e in dq._queue] == [("alice", None)]


@pytest.mark.critical
def test_second_submission_of_a_user_goes_behind_other_users(isolated):
    isolated.http.layout = {"queue_open": True}
    set_queue(sub("alice", "A1"), sub("bob", "B1"), usual("Demo"))
    run(dq.cmd_enter(FakeMessage("!enter", user="alice")))
    assert [(e.get("user"), e["game"], e.get("weight")) for e in dq._queue] == [
        ("alice", "A1", False), ("bob", "B1", False), ("alice", None, True), (None, "Demo", None)]


def test_enter_with_a_name_fills_the_unnamed_submission_and_not_a_named_one(isolated):
    isolated.http.layout = {"queue_open": True}
    set_queue(sub("alice", "A1"), sub("bob", "B1"), sub("alice", weight=True))
    assert run(dq.cmd_enter(FakeMessage("!enter A2", user="alice"))) == "@alice Submission recorded: A2"
    assert [(e["user"], e["game"], e["weight"]) for e in dq._queue] == [
        ("alice", "A1", False), ("bob", "B1", False), ("alice", "A2", True)]


def test_enter_with_a_name_when_all_submissions_are_named_adds_another(isolated):
    isolated.http.layout = {"queue_open": True}
    set_queue(sub("alice", "A1"), sub("bob", "B1"))
    assert run(dq.cmd_enter(FakeMessage("!enter A2", user="alice"))) == "@alice Submission recorded: A2"
    assert [(e["user"], e["game"], e["weight"]) for e in dq._queue] == [
        ("alice", "A1", False), ("bob", "B1", False), ("alice", "A2", True)]


def test_leave_removes_all_submissions_of_the_user(isolated):
    set_queue(sub("Alice", "A1"), sub("bob", "B1"), sub("alice", "A2", weight=True), usual("Demo"))
    assert dq.cmd_leave(FakeMessage("!leave", user="alice")) == "@alice Removed all your submissions from the queue."
    assert dq._queue == [sub("bob", "B1"), usual("Demo")]
    assert saved_queue(isolated) == dq._queue


def test_leave_when_not_in_the_queue():
    set_queue(usual("Demo"))
    assert dq.cmd_leave(FakeMessage("!leave", user="alice")) == "@alice You're not in the queue."
    assert dq._queue == [usual("Demo")]


# ── done log ──────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("entry, ending", [
    (usual("Demo"), "Demo"),
    (sub("alice", "Game"), "alice - Game"),
    (sub("alice"), "alice"),
])
def test_done_log_line(isolated, entry, ending):
    dq._log_done(entry)
    line = (isolated.tmp / "done.txt").read_text(encoding="utf-8")
    prefix = "U" if entry["type"] == "usual" else "S"
    assert re.fullmatch(prefix + r" \d{4}-\d{2}-\d{2} \d{2}:\d{2} " + re.escape(ending) + r"\n", line)


def test_done_log_appends(isolated):
    dq._log_done(usual("One"))
    dq._log_done(usual("Two"))
    assert len((isolated.tmp / "done.txt").read_text(encoding="utf-8").splitlines()) == 2


# ── Twitch category ───────────────────────────────────────────────────────────
def test_viewers_of_a_category_are_added_up():
    twitch = FakeTwitch(streams=[FakeStream(10), FakeStream(5), FakeStream(0)])
    assert run(dq._get_category_viewers(twitch, "42")) == 15


def test_viewer_count_stops_after_500_streams():
    twitch = FakeTwitch(streams=[FakeStream(1)] * 600)
    assert run(dq._get_category_viewers(twitch, "42")) == 500


@pytest.mark.critical
def test_exact_category_match_is_applied(isolated):
    twitch = FakeTwitch({"blue prince": [FakeCategory("1", "Blue Prince Demo"), FakeCategory("2", "Blue Prince")]},
                        streams=[FakeStream(1200), FakeStream(34)])
    result = run(dq.cmd_set(twitch, "b-1", custom_game="blue prince"))
    assert result == "Category set to 'Blue Prince'. Currently 1,234 viewers across all live streams."
    assert twitch.category_changes == [("b-1", "2")]
    assert isolated.opened_urls == ["https://www.twitch.tv/search?term=Blue%20Prince&type=games"]
    assert dq._fuzzy_pending is None


def test_category_of_the_top_queue_entry_is_used(isolated):
    set_queue(usual("Tom &amp; Jerry"))
    twitch = FakeTwitch({"tom & jerry": [FakeCategory("7", "Tom & Jerry")]})
    assert run(dq.cmd_set(twitch, "b-1")).startswith("Category set to 'Tom & Jerry'.")
    assert twitch.searches == ["Tom & Jerry"]          # the HTML entity is decoded before searching


def test_set_without_a_game_name_on_top():
    set_queue(sub("alice"))
    assert run(dq.cmd_set(FakeTwitch(), "b-1")) == "Cannot set category: Top of queue has no game name associated."
    set_queue()
    assert run(dq.cmd_set(FakeTwitch(), "b-1")) == "Cannot set category: Top of queue has no game name associated."


def test_without_a_twitch_connection_nothing_is_changed():
    assert run(dq._set_twitch_category(None, "b-1", "Game")) == "Category target: 'Game'"
    assert run(dq._set_twitch_category(FakeTwitch(), None, "Game")) == "Category target: 'Game'"
    assert run(dq._apply_category(None, "b-1", FakeCategory("1", "Game"))) == "Category set to 'Game'."


@pytest.mark.critical
def test_no_exact_match_asks_the_owner_to_choose(isolated):
    candidates = [FakeCategory("1", "Slag Run 2"), FakeCategory("2", "Slag Runner")]
    twitch = FakeTwitch({"slag run": candidates})
    result = run(dq.cmd_set(twitch, "b-1", custom_game="Slag Run"))
    assert result == "No exact match for 'Slag Run'. Candidates: 1. Slag Run 2 | 2. Slag Runner — reply with a number or 'no'."
    assert twitch.category_changes == []
    assert dq._fuzzy_pending["candidates"] == candidates


def test_at_most_ten_candidates_are_offered():
    twitch = FakeTwitch({"game": [FakeCategory(str(i), f"Game {i}") for i in range(15)]})
    run(dq.cmd_set(twitch, "b-1", custom_game="game"))
    assert len(dq._fuzzy_pending["candidates"]) == 10


def test_nothing_found_falls_back_to_games_and_demos():
    twitch = FakeTwitch({"games + demos": [FakeCategory("5", "Games"), GAMES_AND_DEMOS]})
    result = run(dq.cmd_set(twitch, "b-1", custom_game="Unknown Game"))
    assert result == "No category found for 'Unknown Game'. Category set to 'Games + Demos'."
    assert twitch.category_changes == [("b-1", "2634")]


def test_nothing_found_and_no_fallback_category():
    assert run(dq.cmd_set(FakeTwitch(), "b-1", custom_game="Unknown Game")) == "Failed to set category for 'Unknown Game'."


# ── answering a category choice ───────────────────────────────────────────────
def pending(twitch, *names):
    dq._fuzzy_pending = {"candidates": [FakeCategory(str(i + 1), n) for i, n in enumerate(names)],
                         "game": "x", "twitch": twitch, "broadcaster_id": "b-1"}


def test_answer_without_a_pending_choice():
    assert run(dq.resolve_fuzzy_answer("1", FakeTwitch(), "b-1")) is None


@pytest.mark.critical
def test_answer_with_a_number_applies_that_candidate(isolated):
    twitch = FakeTwitch()
    pending(twitch, "First", "Second")
    assert run(dq.resolve_fuzzy_answer(" 2 ", twitch, "b-1")).startswith("Category set to 'Second'.")
    assert twitch.category_changes == [("b-1", "2")]
    assert dq._fuzzy_pending is None


@pytest.mark.parametrize("answer", ["0", "3", "-1"])
def test_answer_with_a_number_out_of_range(answer):
    twitch = FakeTwitch()
    pending(twitch, "First", "Second")
    assert run(dq.resolve_fuzzy_answer(answer, twitch, "b-1")) == "Pick a number between 1 and 2, or 'no'."
    assert dq._fuzzy_pending is not None and twitch.category_changes == []


def test_answer_no_falls_back_to_games_and_demos():
    twitch = FakeTwitch({"games + demos": [GAMES_AND_DEMOS]})
    pending(twitch, "First")
    assert run(dq.resolve_fuzzy_answer("NO", twitch, "b-1")) == "Category set to Games + Demos."
    assert twitch.category_changes == [("b-1", "2634")]
    assert dq._fuzzy_pending is None


def test_answer_no_when_the_fallback_category_is_not_found():
    twitch = FakeTwitch()
    pending(twitch, "First")
    assert run(dq.resolve_fuzzy_answer("no", twitch, "b-1")) == "Category set fallback failed."


def test_any_other_text_is_not_an_answer():
    twitch = FakeTwitch()
    pending(twitch, "First")
    assert run(dq.resolve_fuzzy_answer("hello chat", twitch, "b-1")) is None
    assert dq._fuzzy_pending is not None


@pytest.mark.critical
def test_only_the_owner_can_answer_in_chat():
    twitch = FakeTwitch()
    pending(twitch, "First")
    assert run(dq.handle_fuzzy_reply(FakeMessage("1", user="alice"), twitch, "b-1")) is None
    assert twitch.category_changes == []
    assert run(dq.handle_fuzzy_reply(FakeMessage("1", user="DarkShoxx"), twitch, "b-1")).startswith("Category set to 'First'.")


# ── demo shortcuts ────────────────────────────────────────────────────────────
@pytest.mark.parametrize("stem, label", [
    ("Slag Run Demo", "Slag Run"),
    ("demo  of   Things", "of Things"),
    ("Demonstration", "Demonstration"),
    ("  Plain  ", "Plain"),
])
def test_label_from_filename(stem, label):
    assert dq._label_from_filename(stem) == label


def make_shortcut(isolated, name):
    path = isolated.demos / name
    path.write_text("shortcut", encoding="utf-8")
    return path


def test_find_shortcut(isolated):
    slag = make_shortcut(isolated, "Slag Run Demo.lnk")
    tom = make_shortcut(isolated, "Tom & Jerry.url")
    assert dq._find_shortcut("Slag Run") == slag
    assert dq._find_shortcut("slag run") == slag               # capitals ignored as a second try
    assert dq._find_shortcut("Tom &amp; Jerry") == tom         # label stored with an HTML entity
    assert dq._find_shortcut("Unknown") is None


def test_find_shortcut_without_the_demo_folder(isolated, monkeypatch):
    monkeypatch.setattr(dq, "DEMOS_PATH", isolated.tmp / "missing")
    assert dq._find_shortcut("Slag Run") is None


def test_remove_shortcut(isolated):
    path = make_shortcut(isolated, "Slag Run Demo.lnk")
    assert dq._remove_shortcut(sub("alice", "Slag Run")) == ""          # submissions have no shortcut
    assert dq._remove_shortcut(usual("Other")) == "No shortcut found to remove for 'Other'."
    assert path.exists()
    assert dq._remove_shortcut(usual("Slag Run")) == "Removed shortcut 'Slag Run Demo.lnk'."
    assert not path.exists()


def test_remove_shortcut_can_be_switched_off(isolated, monkeypatch):
    path = make_shortcut(isolated, "Slag Run Demo.lnk")
    monkeypatch.setattr(dq, "REMOVE_PLAYED_SHORTCUTS", False)
    assert dq._remove_shortcut(usual("Slag Run")) == ""
    assert path.exists()


def test_remove_shortcut_reports_a_file_that_cannot_be_deleted(isolated, monkeypatch):
    make_shortcut(isolated, "Slag Run Demo.lnk")

    def locked(self, *args, **kwargs):
        raise PermissionError("file is in use")

    monkeypatch.setattr(dq.Path, "unlink", locked)
    assert dq._remove_shortcut(usual("Slag Run")) == "Could not remove shortcut 'Slag Run Demo.lnk': file is in use"


def test_launch_shortcut(isolated):
    path = make_shortcut(isolated, "Slag Run Demo.lnk")
    assert run(dq._launch_shortcut(sub("alice", "Slag Run"))) == ""
    assert run(dq._launch_shortcut(usual("Other"))) == "No shortcut found to launch for 'Other'."
    assert isolated.started_files == []
    assert run(dq._launch_shortcut(usual("Slag Run"))) == "Launched 'Slag Run Demo.lnk'."
    assert isolated.started_files == [str(path)]


def test_launch_shortcut_reports_a_failure(isolated, monkeypatch):
    make_shortcut(isolated, "Slag Run Demo.lnk")

    def broken(path):
        raise OSError("no program for this file")

    monkeypatch.setattr(dq.os, "startfile", broken)
    assert run(dq._launch_shortcut(usual("Slag Run"))) == "Could not launch 'Slag Run Demo.lnk': no program for this file"


# ── !start ────────────────────────────────────────────────────────────────────
def test_start_on_an_empty_queue():
    assert run(dq.cmd_start(FakeTwitch(), "b-1")) == "The queue is empty."


@pytest.mark.critical
def test_start_sets_the_category_and_launches_the_current_demo_and_removes_nothing(isolated):
    write_labels(isolated, "Slag Run", "Other Game")
    first = make_shortcut(isolated, "Slag Run Demo.lnk")
    second = make_shortcut(isolated, "Other Game Demo.lnk")
    set_queue(usual("Slag Run"), usual("Other Game"))
    twitch = FakeTwitch({"slag run": [FakeCategory("7", "Slag Run")]})

    result = run(dq.cmd_start(twitch, "b-1"))

    assert result == ("Starting: [Usual] Slag Run. Category set to 'Slag Run'. "
                      "Currently 0 viewers across all live streams. Launched 'Slag Run Demo.lnk'.")
    assert dq._queue == [usual("Slag Run"), usual("Other Game")]
    assert labels_on_disk(isolated) == ["Slag Run", "Other Game"]
    assert not (isolated.tmp / "done.txt").exists()
    assert first.exists() and second.exists()
    assert isolated.started_files == [str(first)]
    assert twitch.category_changes == [("b-1", "7")]


def test_start_can_be_repeated(isolated):
    path = make_shortcut(isolated, "Slag Run Demo.lnk")
    set_queue(usual("Slag Run"))
    twitch = FakeTwitch({"slag run": [FakeCategory("7", "Slag Run")]})
    assert run(dq.cmd_start(twitch, "b-1")) == run(dq.cmd_start(twitch, "b-1"))
    assert isolated.started_files == [str(path), str(path)]
    assert dq._queue == [usual("Slag Run")]


def test_start_on_a_submission_sets_the_category_and_launches_nothing(isolated):
    set_queue(sub("alice", "A1"), usual("Demo"))
    twitch = FakeTwitch({"a1": [FakeCategory("3", "A1")]})
    result = run(dq.cmd_start(twitch, "b-1"))
    assert result.startswith("Starting: [Submission] alice - A1. Category set to 'A1'.")
    assert isolated.started_files == []
    assert len(dq._queue) == 2


def test_start_on_a_submission_without_a_game_name(isolated):
    set_queue(sub("alice", None))
    result = run(dq.cmd_start(FakeTwitch(), "b-1"))
    assert result.endswith("Cannot set category: Top of queue has no game name associated.")
    assert len(dq._queue) == 1


# ── !next ─────────────────────────────────────────────────────────────────────
def test_next_on_an_empty_queue():
    assert run(dq.cmd_next(FakeTwitch(), "b-1")) == "The queue is empty."


@pytest.mark.critical
def test_next_finishes_a_usual_demo_and_starts_the_following_one(isolated):
    write_labels(isolated, "Slag Run", "Other Game")
    first = make_shortcut(isolated, "Slag Run Demo.lnk")
    second = make_shortcut(isolated, "Other Game Demo.lnk")
    set_queue(usual("Slag Run"), usual("Other Game"))
    twitch = FakeTwitch({"other game": [FakeCategory("8", "Other Game")]})

    result = run(dq.cmd_next(twitch, "b-1"))

    assert result == ("Done: [Usual] Slag Run. Category set to 'Other Game'. Currently 0 viewers across all live streams. "
                      "Removed shortcut 'Slag Run Demo.lnk'. Launched 'Other Game Demo.lnk'.")
    assert dq._queue == [usual("Other Game")]
    assert saved_queue(isolated) == [usual("Other Game")]
    assert labels_on_disk(isolated) == ["Other Game"]
    assert (isolated.tmp / "done.txt").read_text(encoding="utf-8").endswith(" Slag Run\n")
    assert not first.exists() and second.exists()
    assert isolated.started_files == [str(second)]
    assert twitch.category_changes == [("b-1", "8")]


def test_next_on_the_last_entry_empties_the_queue(isolated):
    write_labels(isolated, "Slag Run")
    set_queue(usual("Slag Run"))
    result = run(dq.cmd_next(FakeTwitch(), "b-1"))
    assert result == "Done: [Usual] Slag Run. Queue is now empty. No shortcut found to remove for 'Slag Run'."
    assert dq._queue == []


@pytest.mark.critical
def test_next_after_a_first_submission_promotes_the_users_extra_one(isolated):
    set_queue(sub("alice", "A1"), sub("bob", "B1"), sub("alice", "A2", weight=True), usual("Demo"))
    twitch = FakeTwitch({"b1": [FakeCategory("3", "B1")]})
    result = run(dq.cmd_next(twitch, "b-1"))
    assert result.startswith("Done: [Submission] alice - A1. Category set to 'B1'.")
    assert [(e["game"], e.get("weight")) for e in dq._queue] == [("B1", False), ("A2", False), ("Demo", None)]
    assert isolated.started_files == []                 # submissions have no shortcut to launch


def test_next_after_an_extra_submission_keeps_the_order(isolated):
    set_queue(sub("alice", "A2", weight=True), sub("bob", "B2", weight=True, at="2026-01-01T11:00:00"))
    run(dq.cmd_next(FakeTwitch(), "b-1"))
    assert [(e["game"], e["weight"]) for e in dq._queue] == [("B2", True)]
