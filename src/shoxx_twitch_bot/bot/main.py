import asyncio
import math
import os
import random
import socket
import string
import threading
import time
import webbrowser
from typing import List
import win32.win32gui as gui
import win32com.client as the_client
from dotenv import load_dotenv
from twitchAPI.chat import Chat, ChatCommand, ChatMessage, EventData
from twitchAPI.oauth import UserAuthenticationStorageHelper, UserAuthenticator
from twitchAPI.twitch import Twitch
from twitchAPI.type import AuthScope, ChatEvent
from shoxx_twitch_bot.bot.websocket_module import (FILTER_PARAMS, set_filter_param, start_video_queue,
                                                   push_overlay_event, queue_pokemon)
from unidecode import unidecode
from shoxx_twitch_bot.bot.cancer_filter import cancer_ratio, is_cancer_message
import aiohttp
from shoxx_twitch_bot.bot.demo_queue import (
    cmd_reload_labels,
    load_queue,
    cmd_enter, cmd_leave, cmd_current, cmd_peek, cmd_next,
    cmd_open, cmd_close, cmd_bingo,
    handle_fuzzy_reply, resolve_fuzzy_answer,
    queue_is_open, OWNER, cmd_set, get_top_game_name
)


from shoxx_twitch_bot.paths import DATA_DIR, ENV_FILE, OVERLAY_DIR, REPO_ROOT
from shoxx_twitch_bot.bot.pokemon import get_pokemon_type_list, POKETYPES

try:
    import obspython as obs
    IN_OBS = True
    print("[MAIN LOG] OBS Python module loaded successfully. IN_OBS = True")
except ImportError:
    obs = None
    IN_OBS = False
    print("[MAIN LOG] Running outside OBS context. IN_OBS = False")

if obs:
    try:
        obs.script_log(obs.LOG_INFO, "Import phase start")
        import sys
        obs.script_log(obs.LOG_INFO, f"Python exe: {sys.executable}")
    except Exception as e:
        obs.script_log(obs.LOG_ERROR, str(e))

STREAMING_SOFTWARE = "OBS"

if STREAMING_SOFTWARE == "OBS":
    from shoxx_twitch_bot.bot.websocket_module import (LOOM_SONG_DICT, MYST_SONG_DICT,
                                                       OOT_SONG_DICT, POKE_VID_DICT,
                                                       SHIV_SONG_DICT, play_me, SCENE_DICT,
                                                       toggle_webcam_active)
# elif STREAMING_SOFTWARE == "SLOBS":
#     from websocket_module_SLOBS import (LOOM_SONG_DICT, MYST_SONG_DICT,
#                                         OOT_SONG_DICT, play_me, POKE_VID_DICT,
#                                         SCENE_DICT, SHIV_SONG_DICT,
#                                         toggle_webcam_active)

BANFILE = os.path.join(DATA_DIR, "banned-terms.txt")
ENV = str(ENV_FILE)
load_dotenv(ENV)

SE_DASH = "https://streamelements.com/dashboard"
MUSIC_REQUEST_WINDOW_URL = SE_DASH + "/mediarequest/general"
SE_ACTIVITY_FEED_URL = SE_DASH + "/5e9a2c08f268f86e34384b19/activity/popout"
BACKUP_PLAYLIST = (
    "https://www.youtube.com/" +
    "watch?v=ugo6ASPVu9g&list=PL81qmzvK51I2odHo1sarrsWtOtHAQ1hag"
    )

SONG_DICTS = [
    OOT_SONG_DICT,
    LOOM_SONG_DICT,
    SHIV_SONG_DICT,
    MYST_SONG_DICT,
]

MUSIC_HINTS = [key + "\n" for dicti in SONG_DICTS for key, _ in dicti.items()]
MUSIC_HINTS = "".join(MUSIC_HINTS)
BOT_ACCOUNT = "SHOXX"
if BOT_ACCOUNT == "BFTD":
    client_secret = os.getenv("CLIENT_SECRET_BFTD")
    client_id = os.getenv("CLIENT_ID_BFTD")
elif BOT_ACCOUNT == "SHOXX":
    client_secret = os.getenv("CLIENT_SECRET_SHOXX")
    client_id = os.getenv("CLIENT_ID_SHOXX")
else:
    raise Exception("Invalid Bot Account")

HOST = 'localhost'
PORT = 5003
BROADCASTER_ID = os.getenv("BROADCASTER_ID")
if BOT_ACCOUNT == "BFTD":
    MODERATOR_ID = os.getenv("MODERATOR_ID")
elif BOT_ACCOUNT == "SHOXX":
    MODERATOR_ID = os.getenv("BROADCASTER_ID")
else:
    raise Exception("Invalid Bot Account")

OPERA_PATH = os.getenv("OPERA_PATH")

USER_SCOPE = [
    AuthScope.CHAT_READ,
    AuthScope.CHAT_EDIT,
    AuthScope.MODERATOR_MANAGE_BANNED_USERS,
    AuthScope.MODERATOR_MANAGE_CHAT_MESSAGES,
    AuthScope.CHANNEL_MANAGE_BROADCAST
    ]
TARGET_CHANNEL = "darkshoxx"
load_queue()
_twitch = None
ABORT = False
auto_spin = False
INTERFACE = r"C:\Code\GithubRepos\Alt-Tab-Randomizer\interface.txt"
POKE_LOG = os.path.join(DATA_DIR, "pokelog.txt")
TOKEN_FILE = os.path.join(REPO_ROOT, "user_token.json")
BAD_TERMS_START = ["viewersonth", "aiviewersst", "aiviewerstw", "wantpopular", "wannamorevi", "topviewerss", "bestviewers", "cheapviewer", "cheapfollow", "bestfollowe", "viewersstre", "estviewersm"]
BAD_TERMS_END = ["realviewers", "heapviewers", "apfollowers", "stfollowers", "op58.online", "eamboo.live", "vethespace)", "reamboo.org", "xadsxonline", "reamboo.com", "wichmax.com", "romotion.ru"]
BAD_CANDIDATE = "ᐯ𝐼𝐄ᗯ𝑬ᖇＳ 𝕆ᑎ 𝖳ᕼ𝓔 𝕊Ｔᖇᴇᗩᗰ 𝐒𝑇ᖇ𝐄ᗩᗰ_ᑭᖇᴏᗰ𝑂Ｔ𝐼ᴏᑎ 𝑑ᴏ𝚝 𝓻𝑢"
BAD_CANDIDATE_RENDERED_IN_LOG = " 𝐼𝐄 𝑬 Ｓ 𝕆  𝖳 𝓔 𝕊Ｔ ᴇ   𝐒𝑇 𝐄  _  ᴏ 𝑂Ｔ𝐼ᴏ  𝑑ᴏ𝚝 𝓻𝑢"
# Spam often starts by addressing the channel. That part is cut off before the comparison.
CHANNEL_PREFIXES = ("@darkshoxx", "darkshoxx")
BAN_TIMEOUT = 5


def render_emotes(text: str, emotes: dict) -> str:
    print(f"[MAIN LOG] Rendering emotes for text: '{text}' | Emotes dict: {emotes}")
    if not emotes:
        import html
        return html.escape(text)

    ranges = []
    for emote_id, positions in emotes.items():
        for pos in positions:
            ranges.append((int(pos['start_position']), int(pos['end_position']), emote_id))
    ranges.sort(key=lambda x: x[0])

    import html
    import re
    result = []
    cursor = 0
    for start, end, emote_id in ranges:
        result.append(html.escape(text[cursor:start]))
        # The id goes into an HTML attribute: only letters, digits and underscores are used.
        if not re.fullmatch(r'[A-Za-z0-9_]+', str(emote_id)):
            result.append(html.escape(text[start:end+1]))
            cursor = end + 1
            continue
        result.append(
            f'<img src="https://static-cdn.jtvnw.net/emoticons/v2/{emote_id}'
            f'/default/dark/1.0" class="emote" alt="{html.escape(text[start:end+1])}">'
        )
        cursor = end + 1
    result.append(html.escape(text[cursor:]))
    rendered = ''.join(result)
    print(f"[MAIN LOG] Emote rendering result: '{rendered}'")
    return rendered


def put_wheel_in_foreground():
    print("[MAIN LOG] Putting Wheel window in foreground...")
    import pythoncom
    wheel_handles = get_wheel_handle_list()
    print(f"[MAIN LOG] Found wheel handles: {wheel_handles}")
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


def check_for_best_viewers(message: str):
    message_stripped = message.replace('"', "").replace("'", "").replace(
        " ",
        ""
        )
    message_normalized = unidecode(message_stripped)
    message_for_comparsion = message_normalized.lower()
    for prefix in CHANNEL_PREFIXES:
        if message_for_comparsion.startswith(prefix):
            message_for_comparsion = message_for_comparsion[len(prefix):].lstrip(",.:;!-")
            break
    message_trunc_start = message_for_comparsion[:11]
    message_trunc_end = message_for_comparsion[-11:]
    print("truncated message:", message_trunc_start)
    if (message_trunc_start in BAD_TERMS_START):
        print(f"[MAIN LOG] Match found in BAD_TERMS_START for: {message_trunc_start}")
        return True
    if (message_trunc_end in BAD_TERMS_END):
        print(f"[MAIN LOG] Match found in BAD_TERMS_END for: {message_trunc_end}")
        return True
    return False


def check_for_bot(message):
    contains_best_viewers = check_for_best_viewers(message)
    print(f"[MAIN LOG] Bot check result for message '{message}': {contains_best_viewers}")
    return contains_best_viewers


# Set True to also run the check on the OWNER's messages (not only first messages), so you can
# paste BAD_CANDIDATE from your own account. The ban itself still only happens for first messages.
CANCER_TEST_AS_OWNER = False


def check_for_cancer(message: ChatMessage) -> bool:
    """First message made of >80% fancy-unicode lookalike characters (see cancer_filter.py)."""
    owner_test = CANCER_TEST_AS_OWNER and message.user.name.lower() == OWNER.lower()
    if not (message.first or owner_test):
        print(f"[MAIN LOG] Cancer check skipped for {message.user.name}: not their first message")
        return False
    ratio, count = cancer_ratio(message.text)
    is_cancer = is_cancer_message(message.text)
    print(f"[MAIN LOG] Cancer check for {message.user.name}: ratio={ratio:.2f} chars={count} -> {is_cancer}")
    return is_cancer


async def begin_ban_countdown(message: ChatMessage):
    print(f"[MAIN LOG] Starting ban countdown for user: {message.user.name}")
    await message.reply(
        f"Warning! You ({message.user.name}) will be bonked " +
        f"in {BAN_TIMEOUT} seconds! To avoid ban, type 'abort' in chat!"
        )
    for i in range(BAN_TIMEOUT):
        index = BAN_TIMEOUT - i
        await asyncio.sleep(1)
        is_aborted = await get_abort()
        print(f"[MAIN LOG] Ban countdown tick: {index}s remaining | Aborted status: {is_aborted}")
        if (index < 4):
            await message.reply(str(index) + " " + message.user.name + " BOP")
    await asyncio.sleep(1)
    if (is_aborted):
        print(f"[MAIN LOG] Ban countdown aborted for user: {message.user.name}")
        await message.reply("Your Life was spared!")
    else:
        print(f"[MAIN LOG] Ban countdown completed. User {message.user.name} fate sealed.")
        await message.reply("YOUR FATE WAS SEALED! BONK BOP")
        if (message.first):
            return message.user


# Dashboard / HTTP commands whose result is ALSO posted to Twitch chat. Everything else
# (next, reload, set, fuzzy) only logs to the Node console and the dashboard status box.
CHAT_ANNOUNCE_COMMANDS = {"open", "close", "current", "peek"}


async def execute_queue_action(command_name: str, chat_bot=None, custom_arg: str = None):
    """Executes a queue action centrally, posting to Twitch chat and updating Twitch category."""
    command_name = command_name.lower().strip()
    result = None

    if command_name == "next":
        result = await cmd_next(_twitch, BROADCASTER_ID)
    elif command_name == "open":
        result = await cmd_open()
    elif command_name == "close":
        result = await cmd_close()
    elif command_name == "current":
        result = cmd_current()
    elif command_name == "peek":
        result = cmd_peek()
    elif command_name == "reload":
        result = cmd_reload_labels()
        # Update Twitch category after reloading labels
        cat_result = await cmd_set(_twitch, BROADCASTER_ID)
        result += f" {cat_result}"
    elif command_name == "set":
        result = await cmd_set(_twitch, BROADCASTER_ID, custom_game=custom_arg)
    elif command_name == "fuzzy":
        # Stream Deck / dashboard answer to a pending category choice: 'no' or a candidate number
        result = await resolve_fuzzy_answer(custom_arg or "", _twitch, BROADCASTER_ID)
        if result is None:
            result = "No category choice is pending."

    print(f"[QUEUE ACTION LOG] Executed '{command_name}' | Result: {result}")

    if result and chat_bot:
        try:
            print(f"[QUEUE ACTION LOG] Sending message to Twitch chat room: {TARGET_CHANNEL}")
            await chat_bot.send_message(TARGET_CHANNEL, result)
        except Exception as exc:
            print(f"[QUEUE ACTION ERROR] Failed to send chat message: {exc}")

    return result


async def check_message_for_queue(msg: ChatMessage, twitch):
    """Handles all demo queue commands."""
    text  = msg.text.strip()
    parts = text.split(maxsplit=1)
    if not parts:
        return
    lower = parts[0].lower()
    custom_arg = parts[1] if len(parts) > 1 else None

    user  = msg.user.name
    is_owner = user.lower() == OWNER.lower()

    fuzzy_reply = await handle_fuzzy_reply(msg, twitch, BROADCASTER_ID)
    if fuzzy_reply:
        # Fuzzy match responses are owner-only and go to console, not chat
        await push_overlay_event({"type": "log", "message": fuzzy_reply})
        return

    if lower == "!enter":
        if not await queue_is_open():
            await msg.reply("The queue is currently closed.")
            return
        result = await cmd_enter(msg, twitch)
        if result:
            await msg.reply(result)

    elif lower == "!leave":
        result = cmd_leave(msg)
        top = get_top_game_name()
        if top:
            cat_result = await cmd_set(twitch, BROADCASTER_ID)
            # Leave confirmation goes to chat, category change goes to console
            await msg.reply(result)
            await push_overlay_event({"type": "log", "message": cat_result})
        else:
            await msg.reply(result)

    elif lower == "!bingo":
        await msg.reply(cmd_bingo())

    elif lower in ("!next", "!open", "!close", "!current", "!peek", "!reload", "!set"):
        if lower in ("!next", "!open", "!close", "!reload", "!set") and not is_owner:
            return

        action_name = lower.replace("!", "")
        result = await execute_queue_action(action_name, chat_bot=None, custom_arg=custom_arg)
        if result:
            # All owner commands log to console only
            await push_overlay_event({"type": "log", "message": result})


async def check_message_for_violations(bot: Chat, message: ChatMessage) -> bool:
    is_bot = check_for_bot(message.text) or check_for_cancer(message)
    if (is_bot):
        print(f"[MAIN LOG] Violation detected in message: '{message.text}' by user: {message.user.name}")
        to_ban = await begin_ban_countdown(message)
        if (to_ban):
            print(f"[MAIN LOG] Banning user via Twitch API: {to_ban.name} (ID: {to_ban.id})")
            await bot.twitch.ban_user(
                BROADCASTER_ID,
                MODERATOR_ID,
                to_ban.id,
                "GET REKT"
                )
            await push_overlay_event({"type": "ban", "user": to_ban.name})
        return True
    return False


async def auto_spinner(spin):
    print(f"[MAIN LOG] auto_spinner task started. Initial spin arg: {spin}")
    if spin:
        AUTO_SLEEP = 3*60
        while True:
            await asyncio.sleep(1)

            if auto_spin:
                print("[MAIN LOG] auto_spin is enabled. Sending spin...")
                send_spin()
                await asyncio.sleep(AUTO_SLEEP)


async def on_ready(ready_event: EventData):
    print('Bot is ready for work, joining channels')
    print(f"[MAIN LOG] Joining room: {TARGET_CHANNEL}")
    await ready_event.chat.join_room(TARGET_CHANNEL)


async def check_message_for_skip(bot: Chat, msg: ChatMessage):
    if (msg.text.lower() == "skip"):
        print(f"[MAIN LOG] received SKIP command from user {msg.user.name}")
        write_to_file(msg.user.name, INTERFACE)
        await asyncio.sleep(1)
        return True
    return False


def write_to_file(string: str, filename: str) -> None:
    print(f"[MAIN LOG] Writing string '{string}' to file: {filename}")
    with open(filename, mode="w") as file_object:
        file_object.write(string)


async def check_message_for_abort(msg: ChatMessage):
    if (msg.text.lower() == "abort"):
        print(f"[MAIN LOG] received ABORT command from user {msg.user.name}")
        await set_abort(True)
        await asyncio.sleep(BAN_TIMEOUT)
        return True
    return False


async def check_message_for_music_hints(msg: ChatMessage):
    if msg.text[:5] == "hints":
        print(f"[MAIN LOG] hints requested by {msg.user.name}")
        await msg.reply(f"Here are the music hints:{MUSIC_HINTS}")


async def check_message_for_filter(msg: ChatMessage):
    text = msg.text.strip()
    if text.lower() == "!ascii":
        print(f"[MAIN LOG] ASCII filter params requested by {msg.user.name}")
        parts = []
        for name, p in FILTER_PARAMS.items():
            if p["type"] == "bool":
                parts.append(f"{name}={'on' if p['default'] else 'off'}")
            else:
                parts.append(f"{name}={p['default']} [{p['min']}-{p['max']}]")
        await msg.reply("ASCII filter params: " + "  |  ".join(parts))
        return
    if text.lower() == "!asciidefault":
        print(f"[MAIN LOG] Resetting ASCII filter parameters to defaults via request from {msg.user.name}")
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
        if p["type"] == "int":
            value = int(raw_value)
            if not (p["min"] <= value <= p["max"]):
                await msg.reply(f"{param} must be between {p['min']} and {p['max']}.")
                return
        elif p["type"] == "float":
            value = float(raw_value)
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

    print(f"[MAIN LOG] Setting filter param '{param}' to {value}")
    await set_filter_param(param, value)
    await msg.reply(f"ASCII filter: {param} set to {value}.")


async def set_abort(set_to: bool):
    global ABORT
    print(f"[MAIN LOG] Global ABORT set to: {set_to}")
    ABORT = set_to


async def get_abort():
    global ABORT
    return ABORT


async def reply_command(cmd: ChatCommand):
    print(f"[MAIN LOG] Received chat command: !{cmd.name} with params: {cmd.parameter}")
    if len(cmd.parameter) == 0:
        await cmd.reply('you did not tell me what to reply with')
    else:
        await cmd.reply(f'{cmd.user.name}: {cmd.parameter}')


def send_spin():
    print(f"[MAIN LOG] Connecting to socket {HOST}:{PORT} to send spin trigger...")
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.connect((HOST, PORT))
            s.sendall(b'Spin Wheel of Ixupi')
            print(f"[MAIN LOG] Successfully sent 'Spin Wheel of Ixupi' socket message.")
    except Exception as exc:
        print(f"[MAIN LOG ERROR] Socket send_spin failed: {exc}")


def get_opera():
    print(f"[MAIN LOG] Registering Opera browser at path: {OPERA_PATH}")
    import webbrowser
    webbrowser.register(
        'opera', None, webbrowser.BackgroundBrowser(OPERA_PATH)
        )
    webbrowser.get("opera")


async def check_message_for_song(msg: ChatMessage):
    clean_text = msg.text.lower().replace(" ", "")
    print(f"[MAIN LOG] Testing message for song trigger: '{clean_text}'")
    if clean_text in OOT_SONG_DICT.keys():
        print(f"[MAIN LOG] Matched OOT song: {clean_text}")
        await play_me(OOT_SONG_DICT[clean_text], SCENE_DICT["oot"], sleep_time=10)
    elif clean_text in LOOM_SONG_DICT.keys():
        print(f"[MAIN LOG] Matched Loom song: {clean_text}")
        await play_me(LOOM_SONG_DICT[clean_text], SCENE_DICT["loom"], sleep_time=7)
    elif clean_text in SHIV_SONG_DICT.keys():
        print(f"[MAIN LOG] Matched Shivers song: {clean_text}")
        await play_me(SHIV_SONG_DICT[clean_text], SCENE_DICT["shiv"], sleep_time=7)
    elif clean_text in MYST_SONG_DICT.keys():
        print(f"[MAIN LOG] Matched Myst song: {clean_text}")
        await play_me(MYST_SONG_DICT[clean_text], SCENE_DICT["myst"], sleep_time=7)

GEN_POKE_DICT = {
    1: (1, 151),
    2: (152, 251),
    3: (252, 386),
    4: (387, 493),
    5: (494, 649),
    6: (650, 721),
    7: (722, 809),
    8: (810, 905),
    9: (906, 1025),
    }
LAST_DEX = max(dex_max for _, dex_max in GEN_POKE_DICT.values())


def random_pokemon(dex_min, dex_max):
    """A random dex number from dex_min to dex_max, both ends included."""
    chosen = random.randint(dex_min, dex_max)
    print(f"[MAIN LOG] Selected random pokemon index {chosen} between {dex_min} and {dex_max}")
    return chosen


def poke_logger(dex: int):
    print(f"[MAIN LOG] Logging pokemon dex #{dex} to file {POKE_LOG}")
    with open(POKE_LOG, "a") as log_file:
        log_file.write(str(dex) + "\n")


async def check_message_for_pokemon(msg: ChatMessage):
    words = msg.text.split(" ")
    dex = None
    if "pokemon" in words or "Pokemon" in words:
        position = words.index("pokemon") if "pokemon" in words else words.index("Pokemon")
        if len(words) - 1 > position:
            next_word = words[position+1]
            if next_word in POKETYPES:
                poke_type_list = await get_pokemon_type_list(next_word)
                if poke_type_list:      # empty: PokéAPI not reachable, or a type without Pokémon
                    dex = random.sample(poke_type_list, 1)[0]
            elif len(next_word) == 4 and next_word[:3].lower() == "gen":
                try:
                    generation = int(words[position+1][3:])
                    dex_min, dex_max = GEN_POKE_DICT[generation]
                    dex = random_pokemon(dex_min, dex_max)
                except (ValueError, KeyError):      # not a number, or no such generation
                    dex = None
            if not dex:
                try:
                    dex = int(words[position+1])
                except ValueError:
                    dex = None
        if dex not in range(1, LAST_DEX + 1):
            dex = random_pokemon(1, LAST_DEX)
        poke_logger(dex)

        print(f"[MAIN LOG] Enqueuing Pokémon event for dex #{dex}")
        await queue_pokemon(dex)

# async def test_message_for_submission(msg: ChatMessage):
#     words = msg.text.split(" ")
#     if words[0] in ["!add", "add", "submit", "!submit", "queue", "!queue"]:
#         print(f"[MAIN LOG] Submission trigger detected from {msg.user.name}")
#         await msg.reply("No viewerlevels!")


async def check_message_for_banned_terms(bot: Chat, msg: ChatMessage):
    """Deletes the message if one of its words is a banned term.

    Capitals do not matter, and punctuation around a word is ignored: with the term
    "badword", the words "Badword" and "badword!" match, "badwords" does not.
    """
    words = msg.text.split(" ")
    with open(BANFILE) as banned_terms_file:
        content = banned_terms_file.read()
    # Empty lines are skipped: an empty term would match the gap between two spaces.
    banned = {line.strip().lower() for line in content.splitlines() if line.strip()}

    for word in words:
        candidates = {word.lower(), word.strip(string.punctuation).lower()}
        if candidates & banned:
            print(f"[MAIN LOG] Banned word found: '{word}'. Deleting message ID: {msg.id}")
            await bot.twitch.delete_chat_message(
                BROADCASTER_ID,
                MODERATOR_ID,
                msg.id
                )
            return      # one delete request is enough


def tomtest(testword, wordlist):
    return (testword in wordlist) or (wordlist[0].lower() == testword)


async def check_message_for_tom_scott(msg: ChatMessage):
    tomwords = ["tom", "scott"]
    words = msg.text.split(" ")
    if words[0].lower() == "where":
        print("WHERE MSG for tom scott")
        await play_me(None, SCENE_DICT["where"], sleep_time=5)
    elif words[0].lower() == "what":
        print("WHAT MSG for tom scott")
        await play_me(None, SCENE_DICT["what"], sleep_time=5)
    elif tomtest("welcome", words):
        print("WELCOME MSG for tom scott")
        await play_me(None, SCENE_DICT["welcome"], sleep_time=5)
    else:
        for tomword in tomwords:
            if tomtest(tomword, words):
                await play_me(None, SCENE_DICT["tomscott"], sleep_time=5)
                break       # one clip per message, also for "tom scott"


async def check_message_for_outtake(msg: ChatMessage):
    words = msg.text.split(" ")
    if words[0].lower() == "outtake":
        if msg.user.name.lower() == "darkshoxx":
            print("Status: Outtake")
            await play_me(None, SCENE_DICT["outtake"], sleep_time=7)


async def run_check(check, *args, **kwargs):
    """Runs one of the message checks. If it fails, the error is logged and the result is
    None, so that one broken feature does not stop the checks after it or the chat overlay."""
    try:
        return await check(*args, **kwargs)
    except Exception as exc:
        name = getattr(check, "__name__", repr(check))
        print(f"[MAIN LOG ERROR] {name} failed: {exc!r}")
        return None


class InheritedBot(Chat):
    COOLDOWN_DICT = {}

    async def on_message(self, msg):
        print(f"[MAIN LOG] Received message event: [{msg.room.name}] {msg.user.name}: '{msg.text}'")
        is_invalid = await run_check(check_message_for_violations, self, msg)
        await run_check(check_message_for_skip, self, msg)
        await run_check(check_message_for_spin, self, msg)
        await run_check(toggle_autospin, msg=msg)
        is_abort = await run_check(check_message_for_abort, msg)
        await run_check(check_message_for_filter, msg)
        await run_check(check_message_for_song, msg)
        await run_check(check_message_for_music_hints, msg)
        await run_check(check_message_for_pokemon, msg)
        await run_check(check_message_for_queue, msg, _twitch)
        await run_check(check_message_for_tom_scott, msg)
        await run_check(check_message_for_outtake, msg)
        print("is abort:" + str(is_abort))
        if (is_abort):
            print("ABORTED")
            await set_abort(False)
        if (not is_invalid):
            print(f"in {msg.room.name}, {msg.user.name} said {msg.text}")
        else:
            print(
                f"{msg.user.name} Sent an NAUGHTY message in {msg.room.name}!"
                )
        if not is_invalid:
            print(f"[MAIN LOG] Pushing valid chat message to overlay: {msg.user.name}")
            await push_overlay_event({
                "type": "chat",
                "user": msg.user.name,
                "text": render_emotes(msg.text, getattr(msg, 'emotes', None) or {}),
                "isHtml": True,
                "color": getattr(msg.user, 'color', None),
                "badges": list(msg.user.badges.keys()) if msg.user.badges else [],
            })


def kill_inactive_players(bot: InheritedBot):
    players_to_kill = []
    for player, cooldown in bot.COOLDOWN_DICT.items():
        timedelta = abs(math.floor(time.time() - cooldown))
        if timedelta > 60*10:
            players_to_kill.append(player)
    print(f"[MAIN LOG] Removing inactive cooldown players: {players_to_kill}")
    for player in players_to_kill:
        bot.COOLDOWN_DICT.pop(player)


async def toggle_autospin(msg: ChatMessage):
    global auto_spin
    if msg.user.name.lower() == "darkshoxx":
        if msg.text.lower() == "auto":
            if auto_spin:
                print(f"[MAIN LOG] {msg.user.name} turned off Autospin.")
                await msg.reply(
                    f"{msg.user.name} has turned off Autospin!"
                    )
            else:
                print(f"[MAIN LOG] {msg.user.name} turned on Autospin.")
                await msg.reply(
                    f"{msg.user.name} has turned on Autospin!"
                    )
            auto_spin = not auto_spin


async def check_message_for_spin(bot: InheritedBot, msg: ChatMessage):
    if (msg.text.lower() == "spin"):
        print("received SPIN")
        kill_inactive_players(bot)
        if msg.user.name in bot.COOLDOWN_DICT.keys():
            timedelta = abs(math.floor(
                time.time() - bot.COOLDOWN_DICT[msg.user.name]
                ))
            if timedelta < 60:
                print(f"[MAIN LOG] {msg.user.name} failed spin due to cooldown ({60 - timedelta}s remaining)")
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
                    print(f"[MAIN LOG] {msg.user.name} succeeded spin roll!")
                    spin = True
                else:
                    print(f"[MAIN LOG] {msg.user.name} failed spin roll.")
                    await msg.reply(
                        f"{msg.user.name} failed SPIN, better luck next time!"
                        )
                    spin = False
        else:
            bot.COOLDOWN_DICT[msg.user.name] = round(time.time())
            spin = True
        if spin:
            print(f"[MAIN LOG] {msg.user.name} successfully redeemed spin.")
            await msg.reply(f"{msg.user.name} Successfully redeemed SPIN")
            send_spin()
            await push_overlay_event({"type": "spin", "user": msg.user.name})
            spin = False


async def listen_for_overlay_commands(chat_bot):
    """Listens for queue actions triggered by the Web Overlay Dashboard."""
    import aiohttp
    import json

    uri = "ws://localhost:3000"
    while stop_event is not None and not stop_event.is_set():
        try:
            async with aiohttp.ClientSession() as session:
                async with session.ws_connect(uri, timeout=aiohttp.ClientTimeout(total=2)) as ws:
                    print("[WS LOG] Connected to overlay server WebSocket command listener.")
                    async for msg in ws:
                        if stop_event.is_set():
                            break
                        if msg.type == aiohttp.WSMsgType.TEXT:
                            data = json.loads(msg.data)
                            if data.get("type") == "queue_command":
                                cmd = (data.get("command") or "").lower().strip()
                                arg = data.get("arg")
                                print(f"[WS LOG] Received queue command via WebSocket: {cmd} {arg or ''}")
                                try:
                                    result = await execute_queue_action(
                                        cmd,
                                        chat_bot=chat_bot if cmd in CHAT_ANNOUNCE_COMMANDS else None,
                                        custom_arg=arg,
                                    )
                                except Exception as exc:
                                    print(f"[QUEUE ACTION ERROR] '{cmd}' failed: {exc}")
                                    result = f"Command '{cmd}' failed: {exc}"
                                if result:
                                    await push_overlay_event({"type": "log", "message": result})
                        elif msg.type in (aiohttp.WSMsgType.CLOSED, aiohttp.WSMsgType.ERROR):
                            break
        except Exception:
            # Sleep in small increments so shutdown is responsive
            for _ in range(3):
                if stop_event.is_set():
                    break
                await asyncio.sleep(1)

stop_event = None


async def run():
    global stop_event
    stop_event = asyncio.Event()

    print("Bot starting in 2 seconds...")
    print("MSG for tom scott")
    await asyncio.sleep(2)
    print(f"[MAIN LOG] Initializing Twitch client with Client ID: {client_id[:5]}...")
    twitch = await Twitch(client_id, client_secret)
    global _twitch
    _twitch = twitch
    get_opera()
    if BOT_ACCOUNT == "BFTD":
        browser_name = "opera"
    elif BOT_ACCOUNT == "SHOXX":
        browser_name = None
    else:
        raise Exception("How did you even get here??? INVALID BOT ACCOUNT!")

    async def my_user_auth_function(twitch, user_scope):
        print(f"[MAIN LOG] Authenticating user via browser: {browser_name}")
        auth = UserAuthenticator(twitch, user_scope, force_verify=False)

        return await auth.authenticate(browser_name=browser_name)

    helper = UserAuthenticationStorageHelper(
        twitch,
        USER_SCOPE,
        storage_path=TOKEN_FILE,
        auth_generator_func=my_user_auth_function)
    print(f"[MAIN LOG] Binding UserAuthenticationStorageHelper with token path: {TOKEN_FILE}")
    await helper.bind()

    chat = await InheritedBot(twitch)

    chat.register_event(ChatEvent.READY, on_ready)
    chat.register_event(ChatEvent.MESSAGE, chat.on_message)

    chat.register_command('reply', reply_command)

    print("[MAIN LOG] Starting Chat Client...")
    chat.start()

    # Launch dashboard WebSocket command listener
    asyncio.create_task(listen_for_overlay_commands(chat))

    print("[MAIN LOG] Initializing video queue in websocket module...")
    await start_video_queue()

    print("[MAIN LOG] Toggling webcam active status...")
    await toggle_webcam_active()

    print(f"[MAIN LOG] Opening activity feed: {SE_ACTIVITY_FEED_URL}")
    webbrowser.open(SE_ACTIVITY_FEED_URL)

    print(f"[MAIN LOG] Opening playlist: {BACKUP_PLAYLIST}")
    webbrowser.open(BACKUP_PLAYLIST)

    spin = False

    print("[MAIN LOG] Launching auto_spinner task...")
    asyncio.create_task(auto_spinner(spin))

    try:
        if IN_OBS:
            print("[MAIN LOG] Waiting on stop_event (IN_OBS mode)...")
            await stop_event.wait()
        else:
            print("[MAIN LOG] Running in CLI mode. Waiting for user ENTER key...")
            input('press ENTER to stop\n')
    finally:
        print("[MAIN LOG] Cleanup started: stopping chat client and closing Twitch connection.")
        chat.stop()
        await twitch.close()


bot_thread = None
loop = None     # the bot's event loop; set by run_bot()
running = False
node_process = None
import subprocess


def start_bot():
    global bot_thread
    print("[MAIN LOG] start_bot() called.")
    if bot_thread and bot_thread.is_alive():
        print("[MAIN LOG] bot_thread is already alive. Skipping start_bot().")
        return
    bot_thread = threading.Thread(target=run_bot, daemon=True)
    bot_thread.start()
    print("[MAIN LOG] Launched bot_thread.")


def stop_bot():
    global bot_thread, stop_event, loop
    print("[MAIN LOG] stop_bot() called.")
    if loop and loop.is_running() and stop_event is not None:
        print("[MAIN LOG] Signaling stop_event threadsafe...")
        loop.call_soon_threadsafe(stop_event.set)

        # Cancel all remaining pending asyncio tasks in loop
        def _cancel_tasks():
            for task in asyncio.all_tasks(loop):
                task.cancel()
        loop.call_soon_threadsafe(_cancel_tasks)

    if bot_thread and bot_thread.is_alive():
        print("[MAIN LOG] Joining bot_thread with timeout=3s...")
        bot_thread.join(timeout=3)
        print("[MAIN LOG] bot_thread join finished.")


def run_bot():
    global loop
    print("[MAIN LOG] run_bot() starting new event loop...")
    local_loop = asyncio.new_event_loop()
    loop = local_loop
    asyncio.set_event_loop(local_loop)

    try:
        local_loop.run_until_complete(run())
    except asyncio.CancelledError:
        # stop_bot() cancels the loop's tasks: that is a normal stop, not an error.
        print("[MAIN LOG] run_bot() was cancelled by stop_bot().")
    finally:
        print("[MAIN LOG] Closing local event loop in run_bot().")
        local_loop.close()


def script_load(settings):
    global node_process
    print("[MAIN LOG] OBS script_load() called.")
    server_dir = str(OVERLAY_DIR)
    print(f"[MAIN LOG] Starting node server process in {server_dir}...")
    node_process = subprocess.Popen(
        ["node", "server.js"],
        cwd=server_dir,
        creationflags=subprocess.CREATE_NEW_CONSOLE,   # keep node's status window visible (no_console.py skips explicit flags)
    )
    print(f"[MAIN LOG] Node process PID: {node_process.pid}")
    start_bot()


def script_unload():
    print("[MAIN LOG] OBS script_unload() called.")
    stop_bot()
    global node_process
    if node_process:
        print(f"[MAIN LOG] Terminating node process PID: {node_process.pid}")
        try:
            # Force kill the process tree on Windows to ensure node and sub-threads die
            import subprocess
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(node_process.pid)], capture_output=True)
        except Exception as e:
            print(f"[MAIN LOG ERROR] Failed to kill node process: {e}")
        node_process = None
        print("[MAIN LOG] Node process terminated.")


if __name__ == "__main__" and not IN_OBS:
    print("[MAIN LOG] Running main script directly.")
    asyncio.run(run())
