import asyncio
import html
import json
import os
import random
import re
import subprocess
import sys
import threading
import webbrowser

import aiohttp
from dotenv import load_dotenv
from twitchAPI.chat import Chat, ChatCommand, ChatMessage, EventData
from twitchAPI.oauth import UserAuthenticationStorageHelper, UserAuthenticator
from twitchAPI.twitch import Twitch
from twitchAPI.type import AuthScope, ChatEvent
from unidecode import unidecode

# websocket_module stays the first of the bot's own modules, as before: it loads no_console.
from shoxx_twitch_bot.bot.websocket_module import (FILTER_PARAMS, LOOM_SONG_DICT, MYST_SONG_DICT,
                                                   OOT_SONG_DICT, SCENE_DICT, SHIV_SONG_DICT,
                                                   play_me, push_overlay_event, queue_pokemon,
                                                   set_filter_param, start_video_queue,
                                                   toggle_webcam_active)
from shoxx_twitch_bot.bot.cancer_filter import cancer_ratio, is_cancer_message
from shoxx_twitch_bot.bot.demo_queue import (
    cmd_reload_labels,
    cmd_enter, cmd_leave, cmd_current, cmd_peek, cmd_next,
    cmd_open, cmd_close, cmd_bingo,
    handle_fuzzy_reply, resolve_fuzzy_answer,
    queue_is_open, OWNER, cmd_set, get_top_game_name
)
from shoxx_twitch_bot.bot.pokemon import get_pokemon_type_list, POKETYPES
from shoxx_twitch_bot.bot.wheel import auto_spinner, check_message_for_spin, toggle_autospin
from shoxx_twitch_bot.paths import DATA_DIR, ENV_FILE, OVERLAY_DIR, REPO_ROOT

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
        obs.script_log(obs.LOG_INFO, f"Python exe: {sys.executable}")
    except Exception as e:
        obs.script_log(obs.LOG_ERROR, str(e))

ENV = str(ENV_FILE)
load_dotenv(ENV)

SE_DASH = "https://streamelements.com/dashboard"
SE_ACTIVITY_FEED_URL = SE_DASH + "/5e9a2c08f268f86e34384b19/activity/popout"
BACKUP_PLAYLIST = (
    "https://www.youtube.com/" +
    "watch?v=ugo6ASPVu9g&list=PL81qmzvK51I2odHo1sarrsWtOtHAQ1hag"
    )

# The games with song videos: (name for the log, song table, scene, seconds if the length can't be read)
SONG_GAMES = [
    ("OOT", OOT_SONG_DICT, "oot", 10),
    ("Loom", LOOM_SONG_DICT, "loom", 7),
    ("Shivers", SHIV_SONG_DICT, "shiv", 7),
    ("Myst", MYST_SONG_DICT, "myst", 7),
]

MUSIC_HINTS = "".join(key + "\n" for _, songs, _, _ in SONG_GAMES for key in songs)

client_secret = os.getenv("CLIENT_SECRET_SHOXX")
client_id = os.getenv("CLIENT_ID_SHOXX")
BROADCASTER_ID = os.getenv("BROADCASTER_ID")
MODERATOR_ID = BROADCASTER_ID       # the bot runs as the broadcaster's own account

USER_SCOPE = [
    AuthScope.CHAT_READ,
    AuthScope.CHAT_EDIT,
    AuthScope.MODERATOR_MANAGE_BANNED_USERS,
    AuthScope.MODERATOR_MANAGE_CHAT_MESSAGES,
    AuthScope.CHANNEL_MANAGE_BROADCAST
    ]
TARGET_CHANNEL = "darkshoxx"
_twitch = None
ABORT = False
INTERFACE = r"C:\Code\GithubRepos\Alt-Tab-Randomizer\interface.txt"
POKE_LOG = os.path.join(DATA_DIR, "pokelog.txt")
TOKEN_FILE = os.path.join(REPO_ROOT, "user_token.json")
BAD_TERMS_START = ["viewersonth", "aiviewersst", "aiviewerstw", "wantpopular", "wannamorevi", "topviewerss", "bestviewers", "cheapviewer", "cheapfollow", "bestfollowe", "viewersstre", "estviewersm"]
BAD_TERMS_END = ["realviewers", "heapviewers", "apfollowers", "stfollowers", "op58.online", "eamboo.live", "vethespace)", "reamboo.org", "xadsxonline", "reamboo.com", "wichmax.com", "romotion.ru"]
BAD_CANDIDATE = "ᐯ𝐼𝐄ᗯ𝑬ᖇＳ 𝕆ᑎ 𝖳ᕼ𝓔 𝕊Ｔᖇᴇᗩᗰ 𝐒𝑇ᖇ𝐄ᗩᗰ_ᑭᖇᴏᗰ𝑂Ｔ𝐼ᴏᑎ 𝑑ᴏ𝚝 𝓻𝑢"
# Spam often starts by addressing the channel. That part is cut off before the comparison.
CHANNEL_PREFIXES = ("@darkshoxx", "darkshoxx")
BAN_TIMEOUT = 5


def render_emotes(text: str, emotes: dict) -> str:
    print(f"[MAIN LOG] Rendering emotes for text: '{text}' | Emotes dict: {emotes}")
    if not emotes:
        return html.escape(text)

    ranges = []
    for emote_id, positions in emotes.items():
        for pos in positions:
            ranges.append((int(pos['start_position']), int(pos['end_position']), emote_id))
    ranges.sort(key=lambda x: x[0])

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

    print(f"[MAIN LOG] Setting filter param '{param}' to {value}")
    await set_filter_param(param, value)
    await msg.reply(f"ASCII filter: {param} set to {value}.")


async def set_abort(set_to: bool):
    global ABORT
    print(f"[MAIN LOG] Global ABORT set to: {set_to}")
    ABORT = set_to


async def get_abort():
    return ABORT


async def reply_command(cmd: ChatCommand):
    print(f"[MAIN LOG] Received chat command: !{cmd.name} with params: {cmd.parameter}")
    if len(cmd.parameter) == 0:
        await cmd.reply('you did not tell me what to reply with')
    else:
        await cmd.reply(f'{cmd.user.name}: {cmd.parameter}')


async def check_message_for_song(msg: ChatMessage):
    clean_text = msg.text.lower().replace(" ", "")
    print(f"[MAIN LOG] Testing message for song trigger: '{clean_text}'")
    for game, songs, scene, wait in SONG_GAMES:
        if clean_text in songs:
            print(f"[MAIN LOG] Matched {game} song: {clean_text}")
            await play_me(songs[clean_text], SCENE_DICT[scene], sleep_time=wait)
            break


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
        if msg.user.name.lower() == OWNER.lower():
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


async def listen_for_overlay_commands(chat_bot):
    """Listens for queue actions triggered by the Web Overlay Dashboard."""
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
    await asyncio.sleep(2)
    print(f"[MAIN LOG] Initializing Twitch client with Client ID: {client_id[:5]}...")
    twitch = await Twitch(client_id, client_secret)
    global _twitch
    _twitch = twitch

    async def my_user_auth_function(twitch, user_scope):
        print("[MAIN LOG] Authenticating user via the default browser")
        auth = UserAuthenticator(twitch, user_scope, force_verify=False)

        return await auth.authenticate()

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

        # Set the stop event and cancel all remaining asyncio tasks, in one step inside the loop.
        # As two separate calls, the bot could finish and close its loop between them, and the
        # second call then failed with "Event loop is closed".
        def _stop_and_cancel_tasks():
            stop_event.set()
            for task in asyncio.all_tasks(loop):
                task.cancel()
        try:
            loop.call_soon_threadsafe(_stop_and_cancel_tasks)
        except RuntimeError:
            print("[MAIN LOG] The bot's loop was already closed.")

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
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(node_process.pid)], capture_output=True)
        except Exception as e:
            print(f"[MAIN LOG ERROR] Failed to kill node process: {e}")
        node_process = None
        print("[MAIN LOG] Node process terminated.")


if __name__ == "__main__" and not IN_OBS:
    print("[MAIN LOG] Running main script directly.")
    asyncio.run(run())
