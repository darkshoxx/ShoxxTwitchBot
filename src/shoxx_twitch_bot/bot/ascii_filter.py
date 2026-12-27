"""The ASCII filter: chat commands that change the settings of an OBS filter on the webcam.

Everything about the filter is in this file, so that it can be used from the bot or on its own.
It needs nothing from the rest of the bot. It talks to OBS through the OBS WebSocket server
(localhost:4455, password OBS_PW from the environment), to the filter FILTER_NAME on the
source FILTER_SOURCE_NAME.

  set_filter_param(param, value)   set one filter setting in OBS
  check_message_for_filter(msg)    the chat commands:
                                     !ascii                     list the settings
                                     !asciidefault              reset all settings
                                     !filter <setting> <value>  set one

The bot calls check_message_for_filter for every chat message.

From a console, with OBS running and OBS_PW set:
    python -c "import asyncio; from shoxx_twitch_bot.bot.ascii_filter import set_filter_param; asyncio.run(set_filter_param('cells_h', 80))"
"""
import logging
import os

logger = logging.getLogger(__name__)

FILTER_SOURCE_NAME = "5 Facecam Import for Server"
FILTER_NAME = "Phase-E"

FILTER_PARAMS = {
    "cells_h":    {"type": "int",   "default": 160, "min": 1,   "max": 320},
    "cells_v":    {"type": "int",   "default": 40,  "min": 1,   "max": 180},
    "num_colours": {"type": "int",   "default": 4,   "min": 1,   "max": 20},
    "tol_x":      {"type": "float", "default": 0.7, "min": 0.0, "max": 2.0},
    "tol_y":      {"type": "float", "default": 0.7, "min": 0.0, "max": 2.0},
    "tol_sat":    {"type": "float", "default": 0.1, "min": 0.0, "max": 1.0},
    "dyn_sat":    {"type": "bool",  "default": True},
    "dyn_val":    {"type": "bool",  "default": False},
}


async def set_filter_param(param: str, value):
    from obswebsocket import obsws, requests as obs_req      # loaded late: a slow import
    OBS_PW = os.getenv("OBS_PW")
    try:
        ws = obsws("localhost", 4455, OBS_PW)
        ws.connect()
        try:
            ws.call(obs_req.SetSourceFilterSettings(
                sourceName=FILTER_SOURCE_NAME,
                filterName=FILTER_NAME,
                filterSettings={param: value},
                overlay=True,
            ))
        finally:
            ws.disconnect()
    except Exception as exc:
        logger.error(f"set_filter_param failed: {exc!r}", exc_info=logger.isEnabledFor(logging.DEBUG))


async def check_message_for_filter(msg):
    text = msg.text.strip()
    if text.lower() == "!ascii":
        logger.info(f"ASCII filter params requested by {msg.user.name}")
        parts = []
        for name, p in FILTER_PARAMS.items():
            if p["type"] == "bool":
                parts.append(f"{name}={'on' if p['default'] else 'off'}")
            else:
                parts.append(f"{name}={p['default']} [{p['min']}-{p['max']}]")
        await msg.reply("ASCII filter params: " + "  |  ".join(parts))
        return
    if text.lower() == "!asciidefault":
        logger.info(f"Resetting ASCII filter parameters to defaults via request from {msg.user.name}")
        for name, p in FILTER_PARAMS.items():
            await set_filter_param(name, p["default"])
        await msg.reply("ASCII filter reset to defaults.")
        return
    if not text.lower().startswith("!filter "):
        return
    parts = text.split()
    if len(parts) != 3:
        await msg.reply("Usage: !filter <variable> <value>")
        return

    _, param, raw_value = parts
    param = param.lower()

    if param not in FILTER_PARAMS:
        await msg.reply(f"Unknown param '{param}'. Use !ascii to see all params.")
        return

    p = FILTER_PARAMS[param]

    try:
        if p["type"] in ("int", "float"):
            value = int(raw_value) if p["type"] == "int" else float(raw_value)
            if not (p["min"] <= value <= p["max"]):
                await msg.reply(f"{param} must be between {p['min']} and {p['max']}.")
                return
        elif p["type"] == "bool":
            if raw_value.lower() in ("true", "on", "1", "yes"):
                value = True
            elif raw_value.lower() in ("false", "off", "0", "no"):
                value = False
            else:
                await msg.reply(f"{param} must be on/off.")
                return
    except ValueError:
        await msg.reply(f"Invalid value '{raw_value}' for {param}.")
        return

    logger.info(f"Setting filter param '{param}' to {value}")
    await set_filter_param(param, value)
    await msg.reply(f"ASCII filter: {param} set to {value}.")
