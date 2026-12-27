"""The wheel: viewers type "spin" in chat, and a separate wheel program on this PC spins.

Everything about the wheel is in this file, so that it can be used from the bot or on its own.
It needs nothing from the rest of the bot except push_overlay_event (the "spin" alert).

  send_spin()                      tell the wheel program to spin (socket on HOST:PORT)
  put_wheel_in_foreground()        bring the wheel program's window to the front
  check_message_for_spin(bot, msg) the chat command "spin", with a cooldown per viewer
  toggle_autospin(msg)             the owner's chat command "auto"
  auto_spinner(spin)               background task that spins every few minutes while autospin is on

The bot calls check_message_for_spin and toggle_autospin for every chat message and starts
auto_spinner(False), which does nothing: autospin is paused.

From a console, with the wheel program running:
    python -c "from shoxx_twitch_bot.bot.wheel import send_spin; send_spin()"
"""
import asyncio
import logging
import math
import random
import socket
import time
from typing import List

try:
    import win32.win32gui as gui
    import win32com.client as the_client
except ImportError:
    # The Windows package pywin32 is missing: any system other than Windows. The rest of this
    # file, and the bot, still load; only the functions that move windows cannot work.
    gui = None
    the_client = None

from shoxx_twitch_bot.bot.websocket_module import push_overlay_event

logger = logging.getLogger(__name__)

HOST = 'localhost'
PORT = 5003
OWNER = "darkshoxx"     # the only user who may switch autospin; same name as demo_queue.OWNER
auto_spin = False


# ── the wheel program ─────────────────────────────────────────────────────────
def send_spin():
    logger.debug(f"Connecting to socket {HOST}:{PORT} to send spin trigger...")
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.connect((HOST, PORT))
            s.sendall(b'Spin Wheel of Ixupi')
            logger.info("Successfully sent 'Spin Wheel of Ixupi' socket message.")
    except Exception as exc:
        # The usual case: the wheel program is not running.
        logger.warning(f"Socket send_spin failed: {exc!r}")


def put_wheel_in_foreground():
    logger.debug("Putting Wheel window in foreground...")
    import pythoncom
    wheel_handles = get_wheel_handle_list()
    logger.debug(f"Found wheel handles: {wheel_handles}")
    for handle in wheel_handles:
        shell = the_client.Dispatch("WScript.Shell", pythoncom.CoInitialize())
        shell.SendKeys("%")
        gui.SetForegroundWindow(handle)


def get_wheel_handle_list() -> List[int]:
    all_handles_list = get_all_handles()
    returned_handles = []
    for handle in all_handles_list:
        if "WheelV1" in gui.GetWindowText(handle) and (
                "Processing" not in gui.GetWindowText(handle)
                ):
            returned_handles.append(handle)
    return returned_handles


def get_all_handles() -> List:
    current_handle = 0
    while current_handle == 0:
        current_handle = gui.GetForegroundWindow()
    list_of_handles = [current_handle]
    next_handles = get_half_handles(current_handle, "next")
    previous_handles = get_half_handles(current_handle, "previous")
    list_of_handles += next_handles
    list_of_handles += previous_handles
    return list_of_handles


def get_half_handles(current_handle: List[int], direction: str) -> List[int]:
    if direction == "next":
        direction_int = 3
    elif direction == "previous":
        direction_int = 2
    else:
        raise Exception("Invalid search direction")
    got_a_new_window = True
    half_handles_list = []
    while got_a_new_window:
        current_handle = gui.GetWindow(current_handle, direction_int)
        if (current_handle not in half_handles_list) and current_handle != 0:
            half_handles_list.append(current_handle)
        else:
            got_a_new_window = False
    return half_handles_list


# ── chat ──────────────────────────────────────────────────────────────────────
# `bot` is any object with a dict COOLDOWN_DICT (user name -> time of the last spin).
def kill_inactive_players(bot):
    players_to_kill = []
    for player, cooldown in bot.COOLDOWN_DICT.items():
        timedelta = abs(math.floor(time.time() - cooldown))
        if timedelta > 60*10:
            players_to_kill.append(player)
    logger.debug(f"Removing inactive cooldown players: {players_to_kill}")
    for player in players_to_kill:
        bot.COOLDOWN_DICT.pop(player)


async def check_message_for_spin(bot, msg):
    if (msg.text.lower() == "spin"):
        logger.debug("received SPIN")
        kill_inactive_players(bot)
        if msg.user.name in bot.COOLDOWN_DICT.keys():
            timedelta = abs(math.floor(
                time.time() - bot.COOLDOWN_DICT[msg.user.name]
                ))
            if timedelta < 60:
                logger.info(f"{msg.user.name} failed spin due to cooldown ({60 - timedelta}s remaining)")
                await msg.reply(
                    f"{msg.user.name} failed SPIN, still on " +
                    f"cooldown for {60 - timedelta} s"
                    )
                spin = False
            else:
                sample_list = [True] + [False]*len(bot.COOLDOWN_DICT)
                success = random.sample(sample_list, 1)[0]
                bot.COOLDOWN_DICT[msg.user.name] = round(time.time())
                if success:
                    logger.info(f"{msg.user.name} succeeded spin roll!")
                    spin = True
                else:
                    logger.info(f"{msg.user.name} failed spin roll.")
                    await msg.reply(
                        f"{msg.user.name} failed SPIN, better luck next time!"
                        )
                    spin = False
        else:
            bot.COOLDOWN_DICT[msg.user.name] = round(time.time())
            spin = True
        if spin:
            logger.info(f"{msg.user.name} successfully redeemed spin.")
            await msg.reply(f"{msg.user.name} Successfully redeemed SPIN")
            send_spin()
            await push_overlay_event({"type": "spin", "user": msg.user.name})
            spin = False


async def toggle_autospin(msg):
    global auto_spin
    if msg.user.name.lower() == OWNER.lower():
        if msg.text.lower() == "auto":
            if auto_spin:
                logger.info(f"{msg.user.name} turned off Autospin.")
                await msg.reply(
                    f"{msg.user.name} has turned off Autospin!"
                    )
            else:
                logger.info(f"{msg.user.name} turned on Autospin.")
                await msg.reply(
                    f"{msg.user.name} has turned on Autospin!"
                    )
            auto_spin = not auto_spin


async def auto_spinner(spin):
    logger.debug(f"auto_spinner task started. Initial spin arg: {spin}")
    if spin:
        AUTO_SLEEP = 3*60
        while True:
            await asyncio.sleep(1)

            if auto_spin:
                logger.info("auto_spin is enabled. Sending spin...")
                send_spin()
                await asyncio.sleep(AUTO_SLEEP)
