"""wheel.py: the "spin" chat command, autospin, the wheel program's socket and its window."""
import asyncio
import time

import pytest

from shoxx_twitch_bot.bot import main
from shoxx_twitch_bot.bot import wheel
from support import FakeBot, FakeMessage, run


def test_the_bot_uses_the_wheel_module():
    assert main.check_message_for_spin is wheel.check_message_for_spin
    assert main.toggle_autospin is wheel.toggle_autospin
    assert main.auto_spinner is wheel.auto_spinner


# ── wheel spin ────────────────────────────────────────────────────────────────
def test_send_spin_talks_to_the_wheel_program(isolated):
    wheel.send_spin()
    assert isolated.socket.connected_to == [("localhost", 5003)]
    assert isolated.socket.sent == [b"Spin Wheel of Ixupi"]


def test_send_spin_survives_a_missing_wheel_program(isolated):
    isolated.socket.fail = True
    wheel.send_spin()                      # must not raise
    assert isolated.socket.sent == []


@pytest.mark.critical
def test_first_spin_of_a_user_succeeds(isolated):
    bot = FakeBot()
    msg = FakeMessage("SPIN", user="alice")
    run(wheel.check_message_for_spin(bot, msg))
    assert msg.replies == ["alice Successfully redeemed SPIN"]
    assert isolated.socket.sent == [b"Spin Wheel of Ixupi"]
    assert {"type": "spin", "user": "alice"} in isolated.http.events()
    assert "alice" in bot.COOLDOWN_DICT


def test_spin_within_a_minute_is_refused(isolated):
    bot = FakeBot()
    bot.COOLDOWN_DICT["alice"] = round(time.time()) - 20
    msg = FakeMessage("spin", user="alice")
    run(wheel.check_message_for_spin(bot, msg))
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
    monkeypatch.setattr(wheel.random, "sample", lambda population, k: [roll])
    msg = FakeMessage("spin", user="alice")
    run(wheel.check_message_for_spin(bot, msg))
    assert msg.replies == replies
    assert len(isolated.socket.sent) == spins
    assert bot.COOLDOWN_DICT["alice"] > old          # the cooldown starts again either way


def test_spin_ignores_other_messages(isolated):
    bot = FakeBot()
    msg = FakeMessage("spin the wheel")
    run(wheel.check_message_for_spin(bot, msg))
    assert msg.replies == [] and bot.COOLDOWN_DICT == {}


def test_players_inactive_for_ten_minutes_are_forgotten():
    bot = FakeBot()
    now = time.time()
    bot.COOLDOWN_DICT.update({"old": now - 601, "recent": now - 30})
    wheel.kill_inactive_players(bot)
    assert list(bot.COOLDOWN_DICT) == ["recent"]


def test_owner_toggles_autospin():
    on = FakeMessage("AUTO", user="DarkShoxx")
    run(wheel.toggle_autospin(on))
    assert wheel.auto_spin is True
    assert on.replies == ["DarkShoxx has turned on Autospin!"]
    off = FakeMessage("auto", user="darkshoxx")
    run(wheel.toggle_autospin(off))
    assert wheel.auto_spin is False
    assert off.replies == ["darkshoxx has turned off Autospin!"]


def test_viewers_cannot_toggle_autospin():
    msg = FakeMessage("auto", user="alice")
    run(wheel.toggle_autospin(msg))
    assert wheel.auto_spin is False and msg.replies == []


def test_auto_spinner_does_nothing_when_started_with_false(isolated):
    run(wheel.auto_spinner(False))
    assert isolated.socket.sent == []


def test_auto_spinner_spins_while_autospin_is_on(isolated, monkeypatch):
    class Stop(Exception):
        pass

    slept = []

    async def fake_sleep(seconds):
        slept.append(seconds)
        if seconds == 1 and len(slept) == 2:
            wheel.auto_spin = True          # switched on during the second second
        if seconds > 1:
            raise Stop                     # the long wait after a spin: end the test here

    monkeypatch.setattr(asyncio, "sleep", fake_sleep)
    with pytest.raises(Stop):
        run(wheel.auto_spinner(True))
    assert slept == [1, 1, 180]
    assert isolated.socket.sent == [b"Spin Wheel of Ixupi"]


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
    monkeypatch.setattr(wheel, "gui", fake)
    return fake


def test_the_file_loads_without_the_windows_package(monkeypatch):
    """On a system without pywin32 the file, and with it the bot, must still load."""
    import importlib
    import sys

    for name in ("win32", "win32.win32gui", "win32com", "win32com.client"):
        monkeypatch.setitem(sys.modules, name, None)      # None makes "import <name>" fail
    try:
        reloaded = importlib.reload(wheel)
        assert reloaded.gui is None and reloaded.the_client is None
        assert callable(reloaded.check_message_for_spin)
    finally:
        monkeypatch.undo()
        importlib.reload(wheel)                           # back to the real state for the other tests


def test_all_window_handles_are_collected(gui):
    assert wheel.get_all_handles() == [30, 40, 50, 20, 10]


def test_half_handles_rejects_an_unknown_direction(gui):
    with pytest.raises(Exception, match="Invalid search direction"):
        wheel.get_half_handles(30, "sideways")


def test_wheel_windows_are_found_but_not_the_processing_window(gui):
    assert sorted(wheel.get_wheel_handle_list()) == [20, 50]


@pytest.mark.windows
def test_wheel_windows_are_brought_to_the_front(gui, monkeypatch):
    keys = []

    class FakeShell:
        def SendKeys(self, key):
            keys.append(key)

    monkeypatch.setattr(wheel.the_client, "Dispatch", lambda *args: FakeShell())
    wheel.put_wheel_in_foreground()
    assert sorted(gui.set_foreground) == [20, 50]
    assert keys == ["%", "%"]
