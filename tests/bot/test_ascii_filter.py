"""ascii_filter.py: the chat commands of the ASCII filter and the call to OBS."""
import pytest

from shoxx_twitch_bot.bot import ascii_filter
from shoxx_twitch_bot.bot import main
from support import FakeMessage, run


def test_the_bot_uses_the_filter_module():
    assert main.check_message_for_filter is ascii_filter.check_message_for_filter


# ── chat commands ─────────────────────────────────────────────────────────────
def test_ascii_lists_all_parameters(isolated):
    msg = FakeMessage("!ascii")
    run(ascii_filter.check_message_for_filter(msg))
    reply = msg.replies[0]
    assert reply.startswith("ASCII filter params: ")
    assert "cells_h=160 [1-320]" in reply
    assert "dyn_sat=on" in reply and "dyn_val=off" in reply
    assert isolated.obs.requests == []


def test_asciidefault_resets_every_parameter(isolated):
    msg = FakeMessage("!asciidefault")
    run(ascii_filter.check_message_for_filter(msg))
    assert msg.replies == ["ASCII filter reset to defaults."]
    sent = {}
    for name, data in isolated.obs.requests:
        assert name == "SetSourceFilterSettings"
        sent.update(data["filterSettings"])
    assert sent == {name: p["default"] for name, p in ascii_filter.FILTER_PARAMS.items()}


@pytest.mark.parametrize("text, value", [
    ("!filter cells_h 80", 80),
    ("!FILTER CELLS_H 80", 80),
    ("!filter tol_x 1.5", 1.5),
    ("!filter dyn_val on", True),
    ("!filter dyn_sat no", False),
])
def test_filter_sets_a_value_in_obs(isolated, text, value):
    msg = FakeMessage(text)
    run(ascii_filter.check_message_for_filter(msg))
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
    run(ascii_filter.check_message_for_filter(msg))
    assert msg.replies == [reply]
    assert isolated.obs.requests == []


def test_filter_ignores_other_messages(isolated):
    msg = FakeMessage("filter cells_h 80")
    run(ascii_filter.check_message_for_filter(msg))
    assert msg.replies == [] and isolated.obs.requests == []


# ── OBS ───────────────────────────────────────────────────────────────────────
def test_filter_value_is_sent_to_obs(isolated):
    run(ascii_filter.set_filter_param("cells_h", 80))
    assert isolated.obs.address == ("localhost", 4455)
    assert isolated.obs.requests == [("SetSourceFilterSettings", {
        "sourceName": ascii_filter.FILTER_SOURCE_NAME, "filterName": ascii_filter.FILTER_NAME,
        "filterSettings": {"cells_h": 80}, "overlay": True})]
    assert isolated.obs.disconnected == 1


def test_filter_survives_obs_not_running(isolated):
    isolated.obs.fail_connect = True
    run(ascii_filter.set_filter_param("cells_h", 80))               # must not raise
    assert isolated.obs.requests == []


def test_filter_parameter_table_is_consistent():
    for name, p in ascii_filter.FILTER_PARAMS.items():
        assert p["type"] in ("int", "float", "bool"), name
        if p["type"] != "bool":
            assert p["min"] <= p["default"] <= p["max"], name
