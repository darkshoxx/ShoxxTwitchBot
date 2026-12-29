"""main.py working together with demo_queue.py and websocket_module.py.

Only the outside world is replaced (Twitch, overlay server, OBS, wheel program, browser).
The bot's own modules run for real and talk to each other.
"""
import asyncio
import json
import subprocess

import pytest

from shoxx_twitch_bot.bot import demo_queue as dq
from shoxx_twitch_bot.bot import main
from shoxx_twitch_bot.bot import websocket_module as wm
from support import FakeBot, FakeCategory, FakeMessage, FakeTwitch, run

pytestmark = pytest.mark.integration


def log_messages(isolated):
    return [e["message"] for e in isolated.http.events() if e["type"] == "log"]


def usual(game):
    return {"type": "usual", "game": game}


def sub(user, game=None, weight=False):
    return {"type": "submission", "user": user, "game": game, "weight": weight, "submitted_at": "2026-01-01T10:00:00"}


# ── queue commands typed in chat ──────────────────────────────────────────────
@pytest.mark.parametrize("text", ["", "   "])
def test_empty_message_is_ignored_by_the_queue_handler(isolated, text):
    """Was known bug KB09: an empty message raised IndexError."""
    msg = FakeMessage(text)
    run(main.check_message_for_queue(msg, None))
    assert msg.replies == []
    assert isolated.http.events() == []


def test_enter_while_closed(isolated):
    msg = FakeMessage("!enter", user="alice")
    run(main.check_message_for_queue(msg, None))
    assert msg.replies == ["The queue is currently closed."]
    assert dq._queue == []


@pytest.mark.critical
def test_viewer_enters_and_names_the_game_with_a_second_enter(isolated):
    isolated.http.layout = {"queue_open": True}
    enter = FakeMessage("!ENTER", user="alice")
    chatter = FakeMessage("lol", user="alice")
    name = FakeMessage("!enter Blue Prince", user="alice")
    for msg in (enter, chatter, name):
        run(main.check_message_for_queue(msg, None))

    assert enter.replies == ["@alice You're in the queue as 'alice'. To name your game, type !enter <game name>."]
    assert chatter.replies == []                              # ordinary chat is not taken as the game name
    assert name.replies == ["@alice Submission recorded: Blue Prince"]
    assert [(e["user"], e["game"]) for e in dq._queue] == [("alice", "Blue Prince")]
    saved = json.loads((isolated.tmp / "current-queue.json").read_text(encoding="utf-8"))
    assert saved[0]["game"] == "Blue Prince"


def test_viewer_enters_with_the_game_name_at_once(isolated):
    isolated.http.layout = {"queue_open": True}
    msg = FakeMessage("!enter Blue Prince", user="alice")
    run(main.check_message_for_queue(msg, None))
    assert msg.replies == ["@alice Submission recorded: Blue Prince"]
    assert [(e["user"], e["game"]) for e in dq._queue] == [("alice", "Blue Prince")]


def test_leave_updates_the_category_for_the_new_top_entry(isolated):
    dq._queue[:] = [sub("alice", "A1"), usual("Demo")]
    twitch = FakeTwitch({"demo": [FakeCategory("4", "Demo")]})
    msg = FakeMessage("!leave", user="alice")
    run(main.check_message_for_queue(msg, twitch))
    assert msg.replies == ["@alice Removed all your submissions from the queue."]
    assert twitch.category_changes == [("broadcaster-1", "4")]
    assert log_messages(isolated)[0].startswith("Category set to 'Demo'.")


def test_leave_on_an_empty_queue(isolated):
    msg = FakeMessage("!leave", user="alice")
    run(main.check_message_for_queue(msg, FakeTwitch()))
    assert msg.replies == ["@alice You're not in the queue."]
    assert isolated.http.events() == []


def test_bingo_link_is_posted(isolated):
    msg = FakeMessage("!bingo", user="alice")
    run(main.check_message_for_queue(msg, None))
    assert msg.replies == ["Generate your bingo card here: https://bingobaker.com#6ab178cff57bd77c"]


def test_viewers_may_ask_for_current_and_peek(isolated):
    dq._queue[:] = [usual("One"), usual("Two")]
    run(main.check_message_for_queue(FakeMessage("!current", user="alice"), None))
    run(main.check_message_for_queue(FakeMessage("!peek", user="alice"), None))
    assert log_messages(isolated) == ["Current: [Usual] One", "Next up: [Usual] Two"]


@pytest.mark.critical
@pytest.mark.parametrize("command", ["!next", "!start", "!open", "!close", "!reload", "!set Some Game"])
def test_owner_commands_are_ignored_for_viewers(isolated, command):
    dq._queue[:] = [usual("One"), usual("Two")]
    main._twitch = FakeTwitch()
    run(main.check_message_for_queue(FakeMessage(command, user="alice"), main._twitch))
    assert dq._queue == [usual("One"), usual("Two")]
    assert isolated.http.calls == []
    assert main._twitch.category_changes == []


@pytest.mark.critical
def test_owner_moves_the_queue_on_with_next(isolated):
    (isolated.tmp / "files.txt").write_text("One\nTwo\n", encoding="utf-8")
    dq._queue[:] = [usual("One"), usual("Two")]
    main._twitch = FakeTwitch({"two": [FakeCategory("2", "Two")]})
    run(main.check_message_for_queue(FakeMessage("!next", user="DarkShoxx"), main._twitch))
    assert dq._queue == [usual("Two")]
    assert main._twitch.category_changes == [("broadcaster-1", "2")]
    assert log_messages(isolated)[0].startswith("Done: [Usual] One. Category set to 'Two'.")
    assert (isolated.tmp / "files.txt").read_text(encoding="utf-8") == "Two\n"


@pytest.mark.critical
def test_owner_starts_the_current_entry_without_moving_the_queue(isolated):
    (isolated.tmp / "files.txt").write_text("One\nTwo\n", encoding="utf-8")
    dq._queue[:] = [usual("One"), usual("Two")]
    main._twitch = FakeTwitch({"one": [FakeCategory("1", "One")]})
    run(main.check_message_for_queue(FakeMessage("!start", user="DarkShoxx"), main._twitch))
    assert dq._queue == [usual("One"), usual("Two")]
    assert main._twitch.category_changes == [("broadcaster-1", "1")]
    assert log_messages(isolated)[0].startswith("Starting: [Usual] One. Category set to 'One'.")
    assert (isolated.tmp / "files.txt").read_text(encoding="utf-8") == "One\nTwo\n"


def test_queue_action_start_is_not_posted_to_chat(isolated):
    dq._queue[:] = [sub("alice", "A1")]
    main._twitch = FakeTwitch({"a1": [FakeCategory("3", "A1")]})
    assert run(main.execute_queue_action("start")).startswith("Starting: [Submission] alice - A1.")
    assert "start" not in main.CHAT_ANNOUNCE_COMMANDS


def test_owner_sets_a_category_by_name_and_then_picks_a_candidate(isolated):
    main._twitch = FakeTwitch({"slag run": [FakeCategory("1", "Slag Run 2"), FakeCategory("2", "Slag Runner")]})
    run(main.check_message_for_queue(FakeMessage("!set Slag Run", user="darkshoxx"), main._twitch))
    assert log_messages(isolated)[-1].startswith("No exact match for 'Slag Run'.")
    # a viewer typing a number changes nothing
    run(main.check_message_for_queue(FakeMessage("1", user="alice"), main._twitch))
    assert main._twitch.category_changes == []
    # the owner's number is the answer
    run(main.check_message_for_queue(FakeMessage("2", user="darkshoxx"), main._twitch))
    assert main._twitch.category_changes == [("broadcaster-1", "2")]
    assert log_messages(isolated)[-1].startswith("Category set to 'Slag Runner'.")


def test_other_chat_messages_do_not_touch_the_queue(isolated):
    dq._queue[:] = [usual("One")]
    msg = FakeMessage("hello chat", user="alice")
    run(main.check_message_for_queue(msg, None))
    assert msg.replies == [] and isolated.http.calls == [] and dq._queue == [usual("One")]


# ── queue actions from the dashboard / Stream Deck ────────────────────────────
def test_queue_action_open_close_current_peek(isolated):
    dq._queue[:] = [usual("One"), usual("Two")]
    bot = FakeBot()
    assert run(main.execute_queue_action(" OPEN ", chat_bot=bot)) == "Queue is now open! Use !enter to join."
    assert run(main.execute_queue_action("close", chat_bot=bot)) == "Queue is now closed."
    assert run(main.execute_queue_action("current", chat_bot=bot)) == "Current: [Usual] One"
    assert run(main.execute_queue_action("peek", chat_bot=bot)) == "Next up: [Usual] Two"
    assert [text for channel, text in bot.sent] == ["Queue is now open! Use !enter to join.", "Queue is now closed.",
                                                    "Current: [Usual] One", "Next up: [Usual] Two"]
    assert {channel for channel, text in bot.sent} == {"darkshoxx"}


def test_queue_action_reload_also_sets_the_category(isolated):
    (isolated.tmp / "files.txt").write_text("Fresh Demo\n", encoding="utf-8")
    main._twitch = FakeTwitch({"fresh demo": [FakeCategory("6", "Fresh Demo")]})
    result = run(main.execute_queue_action("reload"))
    assert result.startswith("Reloaded labels from files.txt. (1 usual demos, 1 total in queue). Category set to 'Fresh Demo'.")
    assert main._twitch.category_changes == [("broadcaster-1", "6")]


def test_queue_action_set_and_fuzzy(isolated):
    main._twitch = FakeTwitch({"slag run": [FakeCategory("1", "Slag Run 2")]})
    assert run(main.execute_queue_action("fuzzy", custom_arg="1")) == "No category choice is pending."
    assert run(main.execute_queue_action("set", custom_arg="Slag Run")).startswith("No exact match")
    assert run(main.execute_queue_action("fuzzy", custom_arg="1")).startswith("Category set to 'Slag Run 2'.")
    assert run(main.execute_queue_action("fuzzy")) == "No category choice is pending."


def test_queue_action_next(isolated):
    dq._queue[:] = [sub("alice", "A1")]
    assert run(main.execute_queue_action("next")) == "Done: [Submission] alice - A1. Queue is now empty."


def test_unknown_queue_action_does_nothing(isolated):
    bot = FakeBot()
    assert run(main.execute_queue_action("dance", chat_bot=bot)) is None
    assert bot.sent == []


def test_queue_action_survives_a_chat_that_cannot_send(isolated):
    assert run(main.execute_queue_action("current", chat_bot=FakeBot(fail_send=True))) == "The queue is empty."


# ── commands arriving over the overlay server's WebSocket ─────────────────────
def listen(isolated, messages, bot, connections=1):
    """Run the listener until it has connected `connections` times, then stop it."""
    isolated.http.ws_messages = messages

    def stop_after_enough_connections():
        if isolated.http.ws_connects > connections:
            main.stop_event.set()

    isolated.http.on_ws_connect = stop_after_enough_connections

    async def scenario():
        main.stop_event = asyncio.Event()
        await main.listen_for_overlay_commands(bot)

    run(scenario())


@pytest.mark.critical
def test_dashboard_command_is_executed_and_announced(isolated):
    dq._queue[:] = [usual("One"), usual("Two")]
    bot = FakeBot()
    listen(isolated, [isolated.http.ws_text({"type": "chat", "text": "ignored"}),
                      isolated.http.ws_text({"type": "queue_command", "command": " Current "})], bot)
    assert bot.sent == [("darkshoxx", "Current: [Usual] One")]
    assert log_messages(isolated) == ["Current: [Usual] One"]


def test_dashboard_next_is_logged_but_not_posted_to_chat(isolated):
    dq._queue[:] = [sub("alice", "A1")]
    bot = FakeBot()
    listen(isolated, [isolated.http.ws_text({"type": "queue_command", "command": "next"})], bot)
    assert bot.sent == []
    assert log_messages(isolated) == ["Done: [Submission] alice - A1. Queue is now empty."]


def test_dashboard_command_with_an_argument(isolated):
    main._twitch = FakeTwitch({"blue prince": [FakeCategory("9", "Blue Prince")]})
    listen(isolated, [isolated.http.ws_text({"type": "queue_command", "command": "set", "arg": "Blue Prince"})], FakeBot())
    assert main._twitch.category_changes == [("broadcaster-1", "9")]


def test_a_failing_dashboard_command_is_reported(isolated, monkeypatch):
    async def broken(*args, **kwargs):
        raise RuntimeError("twitch is down")

    monkeypatch.setattr(main, "execute_queue_action", broken)
    listen(isolated, [isolated.http.ws_text({"type": "queue_command", "command": "next"})], FakeBot())
    assert log_messages(isolated) == ["Command 'next' failed: twitch is down"]


def test_listener_reconnects_after_the_server_closes_the_connection(isolated):
    dq._queue[:] = [usual("One")]
    bot = FakeBot()
    listen(isolated, [isolated.http.ws_closed(),
                      isolated.http.ws_text({"type": "queue_command", "command": "current"})], bot, connections=2)
    assert isolated.http.ws_connects == 3
    assert bot.sent == []                    # nothing after the "closed" message is processed


def test_listener_keeps_trying_while_the_server_is_down(isolated, monkeypatch):
    isolated.http.fail = True
    waits = []

    async def fake_sleep(seconds):
        waits.append(seconds)
        if len(waits) == 4:
            main.stop_event.set()

    monkeypatch.setattr(asyncio, "sleep", fake_sleep)

    async def scenario():
        main.stop_event = asyncio.Event()
        await main.listen_for_overlay_commands(FakeBot())

    run(scenario())
    assert waits == [1, 1, 1, 1]             # three seconds after the first failure, stopped during the second wait
    assert isolated.http.ws_connects == 2


def test_listener_does_not_start_without_a_stop_event(isolated):
    run(main.listen_for_overlay_commands(FakeBot()))
    assert isolated.http.ws_connects == 0


# ── one chat message through the whole bot ────────────────────────────────────
def on_message(bot, msg):
    return main.InheritedBot.on_message(bot, msg)


@pytest.mark.critical
def test_normal_message_reaches_the_chat_overlay(isolated, no_sleep):
    bot = FakeBot()
    msg = FakeMessage("hello <b>chat</b> Kappa", user="alice", color="#FF0000",
                      badges={"subscriber": "12", "vip": "1"},
                      emotes={"25": [{"start_position": "18", "end_position": "22"}]})
    run(on_message(bot, msg))
    events = isolated.http.events()
    assert len(events) == 1
    event = events[0]
    assert event["type"] == "chat" and event["user"] == "alice" and event["isHtml"] is True
    assert event["text"].startswith("hello &lt;b&gt;chat&lt;/b&gt; <img ")
    assert event["color"] == "#FF0000"
    assert event["badges"] == ["subscriber", "vip"]
    assert bot.twitch.bans == [] and msg.replies == []


@pytest.mark.critical
def test_spam_message_is_banned_and_kept_off_the_overlay(isolated, no_sleep):
    bot = FakeBot()
    msg = FakeMessage("Best viewers on streamboo.com", user="spammer", first=True, user_id="u-13")
    run(on_message(bot, msg))
    assert [ban[2] for ban in bot.twitch.bans] == ["u-13"]
    assert [e["type"] for e in isolated.http.events()] == ["ban"]


@pytest.mark.critical
def test_abort_from_a_second_chatter_saves_the_first_one(isolated, monkeypatch):
    # A pretend clock: one "second" is ten turns of the event loop. Both messages are handled
    # at the same time, so the order of events is the same as with real seconds, without waiting.
    real_sleep = asyncio.sleep

    async def pretend_sleep(seconds):
        for _ in range(int(seconds * 10)):
            await real_sleep(0)

    monkeypatch.setattr(asyncio, "sleep", pretend_sleep)
    bot = FakeBot()
    spam = FakeMessage("Best viewers on streamboo.com", user="newbie", first=True)
    abort = FakeMessage("abort", user="regular")

    async def scenario():
        countdown = asyncio.create_task(on_message(bot, spam))
        await asyncio.sleep(2)               # "abort" is typed two seconds into the countdown
        await on_message(bot, abort)
        await countdown

    run(scenario())
    assert bot.twitch.bans == []
    assert spam.replies[-1] == "Your Life was spared!"
    assert main.ABORT is False               # reset for the next countdown


def test_spin_message_goes_through_the_whole_chain(isolated, no_sleep):
    bot = FakeBot()
    run(on_message(bot, FakeMessage("spin", user="alice")))
    assert isolated.socket.sent == [b"Spin Wheel of Ixupi"]
    assert [e["type"] for e in isolated.http.events()] == ["spin", "chat"]


def test_song_message_ends_up_in_the_video_queue(isolated, no_sleep):
    async def scenario():
        wm._video_queue = asyncio.Queue()
        wm._main_loop = asyncio.get_running_loop()
        await on_message(FakeBot(), FakeMessage("eced", user="alice"))
        return wm._video_queue.get_nowait()

    assert run(scenario()) == {"type": "video", "src": "/assets/videos/Loom/open.mp4", "duration": 7}


def test_message_without_badges(isolated, no_sleep):
    run(on_message(FakeBot(), FakeMessage("hi", user="alice")))
    assert isolated.http.events()[0]["badges"] == []


@pytest.mark.critical
def test_one_failing_check_does_not_stop_the_others(isolated, no_sleep, monkeypatch, caplog):
    """A broken feature is logged; the checks after it and the chat overlay still run."""
    ran = []

    async def broken(*args, **kwargs):
        raise RuntimeError("song feature is broken")

    async def later_check(msg):
        ran.append(msg.text)

    monkeypatch.setattr(main, "check_message_for_song", broken)
    monkeypatch.setattr(main, "check_message_for_tom_scott", later_check)
    run(on_message(FakeBot(), FakeMessage("hello", user="alice")))
    assert ran == ["hello"]                                           # a check after the broken one
    assert [e["type"] for e in isolated.http.events()] == ["chat"]    # and the overlay
    (error,) = [record for record in caplog.records if record.levelname == "ERROR"]
    assert "failed: RuntimeError('song feature is broken')" in error.getMessage()
    assert error.exc_info is not None                                 # with the place in the code


def test_a_failing_spam_check_counts_as_no_spam(isolated, no_sleep, monkeypatch):
    async def broken(bot, msg):
        raise RuntimeError("down")

    monkeypatch.setattr(main, "check_message_for_violations", broken)
    bot = FakeBot()
    run(on_message(bot, FakeMessage("hello", user="alice")))
    assert bot.twitch.bans == []
    assert [e["type"] for e in isolated.http.events()] == ["chat"]


def test_run_check_passes_the_result_through():
    async def check(value, extra=0):
        return value + extra

    assert run(main.run_check(check, 2, extra=3)) == 5


# ── the video queue worker ────────────────────────────────────────────────────
async def run_worker_with(*payloads):
    await wm.start_video_queue()
    for payload in payloads:
        wm._enqueue_payload(payload)
    await asyncio.wait_for(wm._video_queue.join(), timeout=5)
    wm._consumer_task.cancel()


@pytest.mark.critical
def test_worker_plays_queued_videos_one_after_another(isolated, no_sleep):
    run(run_worker_with({"type": "video", "src": "/assets/videos/a.mp4", "duration": 7},
                        {"type": "video", "src": "/assets/videos/b.mp4", "duration": None}))
    assert isolated.http.events() == [{"type": "video", "src": "/assets/videos/a.mp4", "duration": 7},
                                      {"type": "video", "src": "/assets/videos/b.mp4", "duration": 30}]
    assert [s for s in no_sleep if s in (7, 30)] == [7, 30]       # each video blocks the queue for its length


@pytest.mark.critical
def test_worker_makes_and_plays_the_pokemon_question_and_answer(isolated, no_sleep, monkeypatch):
    made = []
    monkeypatch.setattr(wm, "generate_question_video", lambda dex: made.append(("question", dex)))
    monkeypatch.setattr(wm, "generate_answer_video", lambda dex: made.append(("answer", dex)))
    run(run_worker_with({"type": "pokemon", "dex": 25}))
    assert made == [("question", 25), ("answer", 25)]
    assert isolated.http.events() == [
        {"type": "video", "src": "/assets/videos/Pokemon/question.mp4", "duration": 5},
        {"type": "video", "src": "/assets/videos/Pokemon/answer.mp4", "duration": 5}]
    assert 12 in no_sleep                                         # the guessing time between the two


def test_worker_passes_other_events_on_unchanged(isolated, no_sleep):
    run(run_worker_with({"type": "alert", "text": "hi"}))
    assert isolated.http.events() == [{"type": "alert", "text": "hi"}]


def test_worker_survives_a_video_that_cannot_be_made(isolated, no_sleep, monkeypatch):
    def broken(dex):
        raise RuntimeError("ffmpeg missing")

    monkeypatch.setattr(wm, "generate_question_video", broken)

    async def scenario():
        await wm.start_video_queue()
        wm._enqueue_payload({"type": "pokemon", "dex": 25})
        wm._enqueue_payload({"type": "video", "src": "/assets/videos/a.mp4", "duration": 3})
        while not isolated.http.events():
            await asyncio.sleep(0)
        wm._consumer_task.cancel()

    run(scenario())
    assert isolated.http.events() == [{"type": "video", "src": "/assets/videos/a.mp4", "duration": 3}]


# ── starting and stopping the bot ─────────────────────────────────────────────
class FakeChat:
    """Stands in for the Twitch chat connection (InheritedBot) inside main.run()."""
    instances = []

    def __init__(self, twitch):
        self.twitch = twitch
        self.events, self.commands = {}, {}
        self.started = self.stopped = False
        FakeChat.instances.append(self)

    def __await__(self):
        async def ready():
            return self
        return ready().__await__()

    async def on_message(self, msg):
        pass

    async def send_message(self, channel, text):
        pass

    def register_event(self, event, handler):
        self.events[event] = handler

    def register_command(self, name, handler):
        self.commands[name] = handler

    def start(self):
        self.started = True

    def stop(self):
        self.stopped = True


@pytest.mark.critical
def test_run_starts_everything_and_cleans_up_when_stopped(isolated, no_sleep, monkeypatch):
    FakeChat.instances.clear()
    twitch = FakeTwitch()
    bound = []

    async def fake_twitch_login(client_id, client_secret):
        return twitch

    class FakeAuthHelper:
        def __init__(self, twitch, scope, storage_path, auth_generator_func):
            self.storage_path = storage_path

        async def bind(self):
            bound.append(self.storage_path)

    monkeypatch.setattr(main, "client_id", "client-id-for-tests")
    monkeypatch.setattr(main, "client_secret", "not-a-real-secret")
    monkeypatch.setattr(main, "Twitch", fake_twitch_login)
    monkeypatch.setattr(main, "UserAuthenticationStorageHelper", FakeAuthHelper)
    monkeypatch.setattr(main, "InheritedBot", FakeChat)
    monkeypatch.setattr(main, "IN_OBS", True)
    # the bot stops as soon as its command listener has connected to the overlay server
    isolated.http.on_ws_connect = lambda: main.stop_event.set()

    run(main.run())

    chat = FakeChat.instances[0]
    assert main._twitch is twitch
    assert bound == [main.TOKEN_FILE]
    assert chat.started and chat.stopped and twitch.closed
    assert main.ChatEvent.READY in chat.events and main.ChatEvent.MESSAGE in chat.events
    assert chat.commands == {"reply": main.reply_command}
    assert isolated.opened_urls == [main.SE_ACTIVITY_FEED_URL, main.BACKUP_PLAYLIST]
    pressed = [name for name, _ in isolated.obs.requests if name == "PressInputPropertiesButton"]
    assert len(pressed) == 2 and isolated.obs.webcam_active       # the webcam: off and on again
    assert isolated.http.ws_connects >= 1


def test_run_outside_obs_waits_for_the_enter_key(isolated, no_sleep, monkeypatch):
    FakeChat.instances.clear()
    twitch = FakeTwitch()
    prompts = []

    async def fake_twitch_login(client_id, client_secret):
        return twitch

    class FakeAuthHelper:
        def __init__(self, *args, **kwargs):
            pass

        async def bind(self):
            pass

    monkeypatch.setattr(main, "client_id", "client-id-for-tests")
    monkeypatch.setattr(main, "Twitch", fake_twitch_login)
    monkeypatch.setattr(main, "UserAuthenticationStorageHelper", FakeAuthHelper)
    monkeypatch.setattr(main, "InheritedBot", FakeChat)
    monkeypatch.setattr(main, "IN_OBS", False)
    monkeypatch.setattr("builtins.input", lambda prompt: prompts.append(prompt) or "")
    # end the command listener at its first connection, otherwise it would reconnect forever
    isolated.http.on_ws_connect = lambda: main.stop_event.set()

    run(main.run())
    assert prompts == ["press ENTER to stop\n"]
    assert FakeChat.instances[0].stopped and twitch.closed


def test_run_bot_runs_the_bot_in_a_new_event_loop(monkeypatch):
    ran = []

    async def fake_run():
        ran.append(asyncio.get_running_loop())

    monkeypatch.setattr(main, "run", fake_run)
    monkeypatch.setattr(main, "loop", None, raising=False)
    main.run_bot()
    assert ran == [main.loop]
    assert main.loop.is_closed()
    asyncio.set_event_loop(None)


def test_start_bot_starts_one_thread_only(monkeypatch):
    release = __import__("threading").Event()
    runs = []

    def fake_run_bot():
        runs.append(1)
        release.wait(timeout=5)

    monkeypatch.setattr(main, "run_bot", fake_run_bot)
    main.start_bot()
    first = main.bot_thread
    main.start_bot()                         # second call while the first thread is alive
    assert main.bot_thread is first
    release.set()
    first.join(timeout=5)
    assert runs == [1]


@pytest.mark.critical
def test_stop_bot_stops_a_running_bot(monkeypatch):
    import threading
    started = threading.Event()

    async def fake_run():
        main.stop_event = asyncio.Event()
        started.set()
        await main.stop_event.wait()

    monkeypatch.setattr(main, "run", fake_run)
    monkeypatch.setattr(main, "loop", None, raising=False)
    main.start_bot()
    assert started.wait(timeout=5)
    main.stop_bot()
    assert not main.bot_thread.is_alive()


def test_stop_bot_survives_a_loop_that_closes_at_the_same_moment(monkeypatch, caplog):
    """The bot can finish on its own between stop_bot()'s check and its call into the loop.
    The call then fails with "Event loop is closed"; that used to end stop_bot() with an error."""
    class ClosingLoop:
        def is_running(self):
            return True

        def call_soon_threadsafe(self, callback):
            raise RuntimeError("Event loop is closed")

    monkeypatch.setattr(main, "loop", ClosingLoop())
    monkeypatch.setattr(main, "stop_event", object())
    monkeypatch.setattr(main, "bot_thread", None)
    main.stop_bot()                              # returns quietly
    assert [record.levelname for record in caplog.records if "already closed" in record.getMessage()] == ["WARNING"]


def test_stop_bot_before_the_bot_ever_ran_does_nothing(monkeypatch):
    """Was known bug KB08: `loop` did not exist before run_bot(), so stop_bot() raised NameError
    (OBS unloading the script right after loading it)."""
    assert hasattr(main, "loop")                 # exists from the start, without run_bot()
    monkeypatch.setattr(main, "loop", None)
    monkeypatch.setattr(main, "bot_thread", None)
    main.stop_bot()                              # returns quietly


def test_run_bot_treats_cancellation_as_a_normal_stop(monkeypatch, caplog):
    """stop_bot() cancels the loop's tasks. That used to end the bot's thread with an
    unhandled CancelledError (an error in the OBS script log at every unload)."""
    async def cancelled_run():
        raise asyncio.CancelledError()

    monkeypatch.setattr(main, "run", cancelled_run)
    monkeypatch.setattr(main, "loop", None)
    main.run_bot()                               # does not raise
    assert main.loop.is_closed()
    assert [record.levelname for record in caplog.records if "cancelled by stop_bot" in record.getMessage()] == ["INFO"]
    asyncio.set_event_loop(None)


@pytest.mark.windows      # script_load opens a new console window for the server: a Windows-only option
def test_script_load_starts_the_overlay_server_and_the_bot(monkeypatch):
    started = []
    launched = []

    class FakeProcess:
        pid = 4242

        def __init__(self, args, **kwargs):
            launched.append((args, kwargs))

    monkeypatch.setattr(subprocess, "Popen", FakeProcess)
    monkeypatch.setattr(main, "start_bot", lambda: started.append(True))
    main.script_load(None)
    args, kwargs = launched[0]
    assert args == ["node", "server.js"]
    assert kwargs["cwd"].endswith("stream-overlay")
    assert kwargs["creationflags"] == subprocess.CREATE_NEW_CONSOLE
    assert started == [True]
    assert main.node_process.pid == 4242


def test_script_unload_stops_the_bot_and_the_overlay_server(monkeypatch):
    stopped = []
    commands = []

    class FakeProcess:
        pid = 4242

    monkeypatch.setattr(main, "stop_bot", lambda: stopped.append(True))
    monkeypatch.setattr(subprocess, "run", lambda cmd, **kwargs: commands.append(cmd))
    main.node_process = FakeProcess()
    main.script_unload()
    assert stopped == [True]
    assert commands == [["taskkill", "/F", "/T", "/PID", "4242"]]
    assert main.node_process is None


def test_script_unload_without_a_server_process(monkeypatch):
    commands = []
    monkeypatch.setattr(main, "stop_bot", lambda: None)
    monkeypatch.setattr(subprocess, "run", lambda cmd, **kwargs: commands.append(cmd))
    main.script_unload()
    assert commands == []
