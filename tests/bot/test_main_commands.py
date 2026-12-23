"""main.py: the chat commands that are not about moderation or the demo queue."""
import asyncio
import time

import pytest

from shoxx_twitch_bot.bot import main
from shoxx_twitch_bot.bot import websocket_module
from support import FakeBot, FakeCommand, FakeMessage, run


@pytest.fixture
def played(monkeypatch):
    """Records what main.py asks the video player to play."""
    calls = []

    async def fake_play_me(index, scene_index, sleep_time=None):
        calls.append((index, scene_index, sleep_time))

    monkeypatch.setattr(main, "play_me", fake_play_me)
    return calls


@pytest.fixture
def queued_pokemon(monkeypatch):
    """Records which Pokémon numbers main.py puts in the video queue."""
    calls = []

    async def fake_queue_pokemon(dex):
        calls.append(dex)

    monkeypatch.setattr(main, "queue_pokemon", fake_queue_pokemon)
    return calls


# ── skip ──────────────────────────────────────────────────────────────────────
def test_skip_writes_the_user_name_for_the_randomizer(isolated, no_sleep):
    assert run(main.check_message_for_skip(FakeBot(), FakeMessage("SKIP", user="alice"))) is True
    assert (isolated.tmp / "interface.txt").read_text() == "alice"


def test_other_text_is_no_skip(isolated, no_sleep):
    assert run(main.check_message_for_skip(FakeBot(), FakeMessage("skip this"))) is False
    assert not (isolated.tmp / "interface.txt").exists()


def test_write_to_file_replaces_the_content(tmp_path):
    target = tmp_path / "out.txt"
    main.write_to_file("first", str(target))
    main.write_to_file("second", str(target))
    assert target.read_text() == "second"


# ── music hints and songs ─────────────────────────────────────────────────────
def test_hints_lists_every_song_code():
    msg = FakeMessage("hints please")
    run(main.check_message_for_music_hints(msg))
    assert len(msg.replies) == 1
    for code in ("<^><^>", "eced", "ramtabobataramba", "c1c2d#2f1a#0"):
        assert code in msg.replies[0]


def test_no_hints_for_other_messages():
    msg = FakeMessage("any hints?")
    run(main.check_message_for_music_hints(msg))
    assert msg.replies == []


@pytest.mark.parametrize("text, video, scene, seconds", [
    ("<^><^>", "OOT/ZelLul.mp4", "7 1 5", 10),
    ("< ^ > < ^ >", "OOT/ZelLul.mp4", "7 1 5", 10),       # spaces are ignored
    ("ECED", "Loom/open.mp4", "7 1 6", 7),                # capitals are ignored
    ("ram ta bo ba ta ram ba", "Shivers/Drums.mp4", "7 1 7", 7),
    ("c1 c2 d#2 f1 a#0", "Myst/Piano2.mp4", "7 1 8", 7),
])
def test_song_code_plays_its_video(played, text, video, scene, seconds):
    run(main.check_message_for_song(FakeMessage(text)))
    assert played == [(video, scene, seconds)]


def test_unknown_song_code_plays_nothing(played):
    run(main.check_message_for_song(FakeMessage("hello")))
    assert played == []


# ── ASCII filter ──────────────────────────────────────────────────────────────
def test_ascii_lists_all_parameters(isolated):
    msg = FakeMessage("!ascii")
    run(main.check_message_for_filter(msg))
    reply = msg.replies[0]
    assert reply.startswith("ASCII filter params: ")
    assert "cells_h=160 [1-320]" in reply
    assert "dyn_sat=on" in reply and "dyn_val=off" in reply
    assert isolated.obs.requests == []


def test_asciidefault_resets_every_parameter(isolated):
    msg = FakeMessage("!asciidefault")
    run(main.check_message_for_filter(msg))
    assert msg.replies == ["ASCII filter reset to defaults."]
    sent = {}
    for name, data in isolated.obs.requests:
        assert name == "SetSourceFilterSettings"
        sent.update(data["filterSettings"])
    assert sent == {name: p["default"] for name, p in websocket_module.FILTER_PARAMS.items()}


@pytest.mark.parametrize("text, value", [
    ("!filter cells_h 80", 80),
    ("!FILTER CELLS_H 80", 80),
    ("!filter tol_x 1.5", 1.5),
    ("!filter dyn_val on", True),
    ("!filter dyn_sat no", False),
])
def test_filter_sets_a_value_in_obs(isolated, text, value):
    msg = FakeMessage(text)
    run(main.check_message_for_filter(msg))
    param = text.split()[1].lower()
    assert isolated.obs.requests[-1][1]["filterSettings"] == {param: value}
    assert msg.replies == [f"ASCII filter: {param} set to {value}."]


@pytest.mark.parametrize("text, reply", [
    ("!filter cells_h", "Usage: !filter <variable> <value>"),
    ("!filter cells_h 1 2", "Usage: !filter <variable> <value>"),
    ("!filter nope 1", "Unknown param 'nope'. Use !ascii to see all params."),
    ("!filter cells_h 999", "cells_h must be between 1 and 320."),
    ("!filter cells_h 0", "cells_h must be between 1 and 320."),
    ("!filter tol_sat 1.5", "tol_sat must be between 0.0 and 1.0."),
    ("!filter dyn_val maybe", "dyn_val must be on/off."),
    ("!filter cells_h abc", "Invalid value 'abc' for cells_h."),
    ("!filter cells_h 1.5", "Invalid value '1.5' for cells_h."),
])
def test_filter_rejects_bad_input(isolated, text, reply):
    msg = FakeMessage(text)
    run(main.check_message_for_filter(msg))
    assert msg.replies == [reply]
    assert isolated.obs.requests == []


def test_filter_ignores_other_messages(isolated):
    msg = FakeMessage("filter cells_h 80")
    run(main.check_message_for_filter(msg))
    assert msg.replies == [] and isolated.obs.requests == []


# ── !reply ────────────────────────────────────────────────────────────────────
def test_reply_command_echoes_its_text():
    cmd = FakeCommand("reply", "hello there", user="alice")
    run(main.reply_command(cmd))
    assert cmd.replies == ["alice: hello there"]


def test_reply_command_without_text():
    cmd = FakeCommand("reply", "")
    run(main.reply_command(cmd))
    assert cmd.replies == ["you did not tell me what to reply with"]


# ── wheel spin ────────────────────────────────────────────────────────────────
def test_send_spin_talks_to_the_wheel_program(isolated):
    main.send_spin()
    assert isolated.socket.connected_to == [("localhost", 5003)]
    assert isolated.socket.sent == [b"Spin Wheel of Ixupi"]


def test_send_spin_survives_a_missing_wheel_program(isolated):
    isolated.socket.fail = True
    main.send_spin()                      # must not raise
    assert isolated.socket.sent == []


@pytest.mark.critical
def test_first_spin_of_a_user_succeeds(isolated):
    bot = FakeBot()
    msg = FakeMessage("SPIN", user="alice")
    run(main.check_message_for_spin(bot, msg))
    assert msg.replies == ["alice Successfully redeemed SPIN"]
    assert isolated.socket.sent == [b"Spin Wheel of Ixupi"]
    assert {"type": "spin", "user": "alice"} in isolated.http.events()
    assert "alice" in bot.COOLDOWN_DICT


def test_spin_within_a_minute_is_refused(isolated):
    bot = FakeBot()
    bot.COOLDOWN_DICT["alice"] = round(time.time()) - 20
    msg = FakeMessage("spin", user="alice")
    run(main.check_message_for_spin(bot, msg))
    assert len(msg.replies) == 1
    assert msg.replies[0].startswith("alice failed SPIN, still on cooldown for ")
    assert isolated.socket.sent == []


@pytest.mark.parametrize("roll, replies, spins", [
    (True, ["alice Successfully redeemed SPIN"], 1),
    (False, ["alice failed SPIN, better luck next time!"], 0),
])
def test_spin_after_the_cooldown_is_a_dice_roll(isolated, monkeypatch, roll, replies, spins):
    bot = FakeBot()
    old = round(time.time()) - 120
    bot.COOLDOWN_DICT["alice"] = old
    monkeypatch.setattr(main.random, "sample", lambda population, k: [roll])
    msg = FakeMessage("spin", user="alice")
    run(main.check_message_for_spin(bot, msg))
    assert msg.replies == replies
    assert len(isolated.socket.sent) == spins
    assert bot.COOLDOWN_DICT["alice"] > old          # the cooldown starts again either way


def test_spin_ignores_other_messages(isolated):
    bot = FakeBot()
    msg = FakeMessage("spin the wheel")
    run(main.check_message_for_spin(bot, msg))
    assert msg.replies == [] and bot.COOLDOWN_DICT == {}


def test_players_inactive_for_ten_minutes_are_forgotten():
    bot = FakeBot()
    now = time.time()
    bot.COOLDOWN_DICT.update({"old": now - 601, "recent": now - 30})
    main.kill_inactive_players(bot)
    assert list(bot.COOLDOWN_DICT) == ["recent"]


def test_owner_toggles_autospin():
    on = FakeMessage("AUTO", user="DarkShoxx")
    run(main.toggle_autospin(on))
    assert main.auto_spin is True
    assert on.replies == ["DarkShoxx has turned on Autospin!"]
    off = FakeMessage("auto", user="darkshoxx")
    run(main.toggle_autospin(off))
    assert main.auto_spin is False
    assert off.replies == ["darkshoxx has turned off Autospin!"]


def test_viewers_cannot_toggle_autospin():
    msg = FakeMessage("auto", user="alice")
    run(main.toggle_autospin(msg))
    assert main.auto_spin is False and msg.replies == []


def test_auto_spinner_does_nothing_when_started_with_false(isolated):
    run(main.auto_spinner(False))
    assert isolated.socket.sent == []


def test_auto_spinner_spins_while_autospin_is_on(isolated, monkeypatch):
    class Stop(Exception):
        pass

    slept = []

    async def fake_sleep(seconds):
        slept.append(seconds)
        if seconds == 1 and len(slept) == 2:
            main.auto_spin = True          # switched on during the second second
        if seconds > 1:
            raise Stop                     # the long wait after a spin: end the test here

    monkeypatch.setattr(asyncio, "sleep", fake_sleep)
    with pytest.raises(Stop):
        run(main.auto_spinner(True))
    assert slept == [1, 1, 180]
    assert isolated.socket.sent == [b"Spin Wheel of Ixupi"]


# ── Pokémon ───────────────────────────────────────────────────────────────────
def logged_dex(isolated):
    return [int(line) for line in (isolated.tmp / "pokelog.txt").read_text().split()]


@pytest.mark.parametrize("text", ["pokemon 25", "Pokemon 25", "show me pokemon 25 now"])
def test_pokemon_with_a_number(isolated, queued_pokemon, text):
    run(main.check_message_for_pokemon(FakeMessage(text)))
    assert queued_pokemon == [25]
    assert logged_dex(isolated) == [25]


def test_pokemon_of_a_generation(isolated, queued_pokemon):
    for _ in range(20):
        run(main.check_message_for_pokemon(FakeMessage("pokemon gen2")))
    assert len(queued_pokemon) == 20
    assert all(152 <= dex <= 251 for dex in queued_pokemon)


def test_pokemon_of_a_type(isolated, queued_pokemon, monkeypatch):
    asked = []

    async def fake_type_list(poke_type):
        asked.append(poke_type)
        return [4, 5, 6]

    monkeypatch.setattr(main, "get_pokemon_type_list", fake_type_list)
    run(main.check_message_for_pokemon(FakeMessage("pokemon fire")))
    assert asked == ["fire"]
    assert queued_pokemon[0] in (4, 5, 6)


@pytest.mark.parametrize("text", ["pokemon", "pokemon please", "pokemon 0", "pokemon 5000", "pokemon -3", "pokemon genx",
                                  "pokemon gen0"])      # gen0: no such generation (was known bug KB03)
def test_pokemon_without_a_usable_number_is_random(isolated, queued_pokemon, text):
    run(main.check_message_for_pokemon(FakeMessage(text)))
    assert len(queued_pokemon) == 1
    assert 1 <= queued_pokemon[0] <= 1025
    assert logged_dex(isolated) == queued_pokemon


def test_the_last_pokemon_can_be_asked_for(isolated, queued_pokemon):
    """Was known bug KB02: 1025 counted as out of range."""
    run(main.check_message_for_pokemon(FakeMessage("pokemon 1025")))
    assert queued_pokemon == [1025]
    assert main.LAST_DEX == 1025


def test_pokemon_type_without_results_gives_a_random_one(isolated, queued_pokemon, monkeypatch):
    """Was known bug KB04: an empty type list (PokéAPI down, or the type "shadow") raised an error."""
    async def empty_list(poke_type):
        return []

    monkeypatch.setattr(main, "get_pokemon_type_list", empty_list)
    run(main.check_message_for_pokemon(FakeMessage("pokemon shadow")))
    assert len(queued_pokemon) == 1
    assert 1 <= queued_pokemon[0] <= 1025


def test_message_without_the_word_pokemon_does_nothing(isolated, queued_pokemon):
    run(main.check_message_for_pokemon(FakeMessage("I like pokemons and POKEMON")))
    assert queued_pokemon == []
    assert not (isolated.tmp / "pokelog.txt").exists()


def test_random_pokemon_covers_its_range_with_both_ends():
    """Was known bug KB01: the upper end was never picked."""
    assert {main.random_pokemon(10, 13) for _ in range(300)} == {10, 11, 12, 13}


def test_poke_logger_appends(isolated):
    main.poke_logger(1)
    main.poke_logger(151)
    assert (isolated.tmp / "pokelog.txt").read_text() == "1\n151\n"


def test_generation_table_has_no_gaps():
    ranges = [main.GEN_POKE_DICT[g] for g in sorted(main.GEN_POKE_DICT)]
    assert ranges[0][0] == 1 and ranges[-1][1] == 1025
    for (_, end), (start, _) in zip(ranges, ranges[1:]):
        assert start == end + 1


# ── Tom Scott clips and outtakes ──────────────────────────────────────────────
@pytest.mark.parametrize("text, scene", [
    ("Where are we", "7 131"),
    ("what is this", "7 132"),
    ("Welcome back", "7 133"),
    ("you are welcome", "7 133"),
    ("I saw tom yesterday", "7 777"),
    ("Scott", "7 777"),
])
def test_tom_scott_words_play_a_clip(played, text, scene):
    run(main.check_message_for_tom_scott(FakeMessage(text)))
    assert played == [(None, scene, 5)]


def test_tom_and_scott_in_one_message_play_one_clip(played, queued_pokemon, isolated):
    """Was known bug KB11: one clip per word. A message that also asks for a Pokémon gets
    one of each."""
    msg = FakeMessage("my favourite pokemon is tom scott")
    run(main.check_message_for_tom_scott(msg))
    run(main.check_message_for_pokemon(msg))
    assert played == [(None, "7 777", 5)]
    assert len(queued_pokemon) == 1


def test_no_tom_scott_clip_for_other_messages(played):
    run(main.check_message_for_tom_scott(FakeMessage("somewhere else")))
    assert played == []


def test_tomtest():
    assert main.tomtest("tom", ["hello", "tom"]) is True
    assert main.tomtest("tom", ["Tom", "hello"]) is True       # first word: capitals ignored
    assert main.tomtest("tom", ["hello", "Tom"]) is False      # later words: exact only


def test_outtake_is_owner_only(played):
    run(main.check_message_for_outtake(FakeMessage("outtake", user="alice")))
    assert played == []
    run(main.check_message_for_outtake(FakeMessage("Outtake now", user="DarkShoxx")))
    assert played == [(None, "7 1 9", 7)]


# ── window handling for the wheel (Windows API replaced by a fake) ────────────
class FakeGui:
    """A row of windows: handle -> title. Window 30 is in the foreground."""
    titles = {10: "Notepad", 20: "WheelV1", 30: "Game", 40: "WheelV1 - Processing", 50: "Other WheelV1 window"}
    order = [10, 20, 30, 40, 50]

    def __init__(self):
        self.foreground_calls = 0
        self.set_foreground = []

    def GetForegroundWindow(self):
        self.foreground_calls += 1
        return 0 if self.foreground_calls == 1 else 30     # first answer: "no window", then a real one

    def GetWindow(self, handle, direction):
        position = self.order.index(handle) + (1 if direction == 3 else -1)
        return self.order[position] if 0 <= position < len(self.order) else 0

    def GetWindowText(self, handle):
        return self.titles[handle]

    def SetForegroundWindow(self, handle):
        self.set_foreground.append(handle)


@pytest.fixture
def gui(monkeypatch):
    fake = FakeGui()
    monkeypatch.setattr(main, "gui", fake)
    return fake


def test_all_window_handles_are_collected(gui):
    assert main.get_all_handles() == [30, 40, 50, 20, 10]


def test_half_handles_rejects_an_unknown_direction(gui):
    with pytest.raises(Exception, match="Invalid search direction"):
        main.get_half_handles(30, "sideways")


def test_wheel_windows_are_found_but_not_the_processing_window(gui):
    assert sorted(main.get_wheel_handle_list()) == [20, 50]


def test_wheel_windows_are_brought_to_the_front(gui, monkeypatch):
    keys = []

    class FakeShell:
        def SendKeys(self, key):
            keys.append(key)

    monkeypatch.setattr(main.the_client, "Dispatch", lambda *args: FakeShell())
    main.put_wheel_in_foreground()
    assert sorted(gui.set_foreground) == [20, 50]
    assert keys == ["%", "%"]


# ── start-up helpers ──────────────────────────────────────────────────────────
def test_on_ready_joins_the_channel():
    joined = []

    class FakeChat:
        async def join_room(self, room):
            joined.append(room)

    class FakeEvent:
        chat = FakeChat()

    run(main.on_ready(FakeEvent()))
    assert joined == ["darkshoxx"]


def test_get_opera_registers_the_browser(monkeypatch):
    import webbrowser
    registered = {}
    monkeypatch.setattr(main, "OPERA_PATH", r"C:\fake\opera.exe")
    monkeypatch.setattr(webbrowser, "register",
                        lambda name, klass, instance=None: registered.update({name: instance}))
    monkeypatch.setattr(webbrowser, "get", lambda name: registered[name])
    main.get_opera()
    assert registered["opera"].name == r"C:\fake\opera.exe"
