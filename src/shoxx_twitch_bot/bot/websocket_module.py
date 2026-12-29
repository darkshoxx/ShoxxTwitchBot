import asyncio
import logging
import os
import random
import urllib.parse
import aiohttp
from dotenv import load_dotenv
from shoxx_twitch_bot.bot.pokemon import generate_question_video, generate_answer_video
from shoxx_twitch_bot.paths import ENV_FILE, VIDEOS_DIR

logger = logging.getLogger(__name__)

ENV = str(ENV_FILE)
load_dotenv(ENV)

OVERLAY_URL = "http://localhost:3000/event"

SCENE_DICT = {
    "loom": "7 1 6",
    "oot": "7 1 5",
    "shiv": "7 1 7",
    "myst": "7 1 8",
    "outtake": "7 1 9",
    "poke": "7 1 4",
    "where": "7 131",
    "what": "7 132",
    "welcome": "7 133",
    "tomscott": "7 777"
}

OOT_SONG_DICT = {
    "<^><^>":    "OOT/ZelLul.mp4",
    ">v^>v^":    "OOT/SunSon.mp4",
    "vava>v>v":  "OOT/BolFir.mp4",
    "^<>^<>":    "OOT/EpoSon.mp4",
    "a^<><>":    "OOT/MinFor.mp4",
    "<>>a<>v":   "OOT/NocSha.mp4",
    "^>^><^":    "OOT/PreLig.mp4",
    "ava>va":    "OOT/ReqSpi.mp4",
    "v><v><":    "OOT/SarSon.mp4",
    "av>><":     "OOT/SerWat.mp4",
    "av^av^":    "OOT/SonSto.mp4",
    ">av>av":    "OOT/SonTin.mp4",
}

LOOM_SONG_DICT = {
    "eced": "Loom/open.mp4",
    "cfgc": "Loom/transcend.mp4",
}

SHIV_SONG_DICT = {
    "ramtabobataramba": "Shivers/Drums.mp4",
}

MYST_SONG_DICT = {
    "c1c2d#2f1a#0": "Myst/Piano2.mp4",
}

POKE_VID_DICT = {
    "question": "Pokemon/question.mp4",
    "answer":   "Pokemon/answer.mp4",
}


POKE_QUEST_WAIT = 5
POKE_ANS_WAIT = 5

# ── Video length ──────────────────────────────────────────────────────────────
# Videos played through play_me / play_video run for their REAL length (read from the mp4),
# so long sequences (Loom, Myst, Shivers, ...) are never cut off. The sleep_time that main.py
# passes is only a fallback for files whose length can't be read. The Pokemon question/answer
# videos keep their own POKE_* values above.
VIDEO_PAD_SECONDS = 1.0       # extra time after the video: load delay + fade-out
MAX_VIDEO_SECONDS = 180       # safety cap so a broken/huge file can't block the queue forever
FALLBACK_VIDEO_SECONDS = 30   # used when neither the file nor the caller gives a length

_video_queue: asyncio.Queue = None
_consumer_task: asyncio.Task = None
_main_loop: asyncio.AbstractEventLoop = None


async def push_overlay_event(payload: dict):
    """POST to overlay server with stream draining to flush TCP buffers immediately."""
    logger.debug(f"Pushing overlay event payload to {OVERLAY_URL}: {payload}")
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(
                OVERLAY_URL,
                json=payload,
                timeout=aiohttp.ClientTimeout(total=2),
            ) as resp:
                logger.debug(f"POST response status code: {resp.status}")
                await resp.read()
    except Exception as exc:
        # Happens for every event while the overlay server is down: the place in the code only at DEBUG.
        logger.error(f"push_overlay_event failed: {exc!r}", exc_info=logger.isEnabledFor(logging.DEBUG))


def _enqueue_payload(payload: dict):
    """Safely adds a payload to the video queue across thread boundaries."""
    if _video_queue is not None and _main_loop is not None:
        try:
            current_loop = asyncio.get_running_loop()
        except RuntimeError:
            current_loop = None

        if current_loop is _main_loop:
            logger.debug(f"Direct put to queue on main loop: {payload}")
            _video_queue.put_nowait(payload)
        else:
            logger.debug(f"Threadsafe scheduling put to queue from secondary thread: {payload}")
            _main_loop.call_soon_threadsafe(_video_queue.put_nowait, payload)
    else:
        logger.warning("_video_queue or _main_loop is None! Cannot enqueue item.")


async def queue_pokemon(dex: int):
    """Enqueues a Pokémon event payload for sequential processing."""
    logger.info(f"Enqueuing pokemon event for dex #{dex}")
    _enqueue_payload({"type": "pokemon", "dex": dex})


async def _video_consumer():
    """Single consumer — handles sequential playback and on-demand video generation."""
    logger.debug("_video_consumer task loop started.")
    while True:
        try:
            logger.debug("Worker waiting on _video_queue.get()...")
            payload = await _video_queue.get()
            logger.debug(f"Worker retrieved item from queue: {payload}")

            event_type = payload.get("type", "video")

            if event_type == "pokemon":
                dex = payload["dex"]

                # 1. Generate Question Video on demand
                logger.info(f"Consumer generating question video for dex #{dex}")
                await asyncio.to_thread(generate_question_video, dex)
                await asyncio.sleep(0.5)

                # Push Question Video
                q_src = f"/assets/videos/{POKE_VID_DICT['question']}"
                logger.debug(f"Pushing question video alert: {q_src}")
                await push_overlay_event({"type": "video", "src": q_src, "duration": POKE_QUEST_WAIT})

                # 2. Wait display delay before generating answer
                logger.debug("Sleeping 12 seconds for chat guessing window...")
                await asyncio.sleep(12)

                # 3. Generate Answer Video on demand
                logger.info(f"Consumer generating answer video for dex #{dex}")
                await asyncio.to_thread(generate_answer_video, dex)
                await asyncio.sleep(0.5)

                # Push Answer Video
                a_src = f"/assets/videos/{POKE_VID_DICT['answer']}"
                logger.debug(f"Pushing answer video alert: {a_src}")
                await push_overlay_event({"type": "video", "src": a_src, "duration": POKE_ANS_WAIT})
                await asyncio.sleep(10)

            else:
                if payload.get("type", "video") == "video" and payload.get("src"):
                    payload["duration"] = await resolve_video_duration(payload["src"], payload.get("duration"))
                await push_overlay_event(payload)
                duration = payload.get("duration") or FALLBACK_VIDEO_SECONDS
                logger.debug(f"Sleeping for duration of video: {duration:.1f}s")
                await asyncio.sleep(duration)

            _video_queue.task_done()
            logger.debug("Video task completed. Task_done called.")
        except Exception as exc:
            logger.exception(f"Exception inside _video_consumer loop: {exc}")


async def start_video_queue():
    """Call once inside the running event loop to initialize queue and consumer."""
    global _video_queue, _consumer_task, _main_loop
    _main_loop = asyncio.get_running_loop()
    logger.debug(f"start_video_queue called inside loop ID: {id(_main_loop)}")
    _video_queue = asyncio.Queue()
    _consumer_task = asyncio.create_task(_video_consumer())
    logger.debug(f"Queue initialized and _consumer_task created: {_consumer_task}")


async def play_video(src: str, duration=None):
    """Tell the alerts overlay to play a video through the queue.
    duration is only a fallback; the real length of the file is used when it can be read."""
    logger.info(f"play_video called with src='{src}', duration={duration}")
    _enqueue_payload({"type": "video", "src": src, "duration": duration})


WEBCAM_INPUT = "BGRemoved Facecam"


def _webcam_is_active(ws, obs_requests) -> bool:
    """What OBS has stored for the webcam's Activate/Deactivate button.
    A reply that cannot be read counts as active, which is OBS's own default."""
    reply = ws.call(obs_requests.GetInputSettings(inputName=WEBCAM_INPUT))
    settings = (getattr(reply, "datain", None) or {}).get("inputSettings") or {}
    return bool(settings.get("active", True))


async def toggle_webcam_active():
    """Restart the webcam so that it always ends switched on.
    The button in OBS only toggles: a camera that is on gets two presses (off, on),
    a camera that is off gets one."""
    from obswebsocket import obsws, requests as obs_requests
    OBS_PW = os.getenv("OBS_PW")
    press = obs_requests.PressInputPropertiesButton
    try:
        ws = obsws("localhost", 4455, OBS_PW)
        ws.connect()
        await asyncio.sleep(1)
        was_active = _webcam_is_active(ws, obs_requests)
        logger.debug(f"Webcam was {'on' if was_active else 'off'} before the restart.")
        if was_active:
            ws.call(press(inputName=WEBCAM_INPUT, propertyName="activate"))
            await asyncio.sleep(1)
        ws.call(press(inputName=WEBCAM_INPUT, propertyName="activate"))
        await asyncio.sleep(1)
        if not _webcam_is_active(ws, obs_requests):
            logger.warning("The webcam is still off after the restart; pressing its button once more.")
            ws.call(press(inputName=WEBCAM_INPUT, propertyName="activate"))
        ws.disconnect()
    except Exception as exc:
        logger.error(f"toggle_webcam_active failed: {exc!r}", exc_info=logger.isEnabledFor(logging.DEBUG))

_ASSET_ROOT = str(VIDEOS_DIR)


def _list_folder(rel):
    folder = os.path.join(_ASSET_ROOT, rel)
    if not os.path.isdir(folder):
        return []
    return sorted(
        f"/assets/videos/{rel}/{f}"
        for f in os.listdir(folder)
        if f.lower().endswith(".mp4")
    )


_duration_cache: dict = {}   # file path -> (mtime, seconds)


def _src_to_path(src: str) -> str:
    """'/assets/videos/Loom/open.mp4' -> absolute path on disk."""
    rel = urllib.parse.unquote(src).split("/assets/videos/", 1)[-1]
    return os.path.join(_ASSET_ROOT, *rel.split("/"))


def _probe_seconds(path: str):
    """Real length of an mp4 in seconds, read in-process with OpenCV (no ffprobe, so no console window).
    Returns None if the file can't be read."""
    try:
        mtime = os.path.getmtime(path)
        cached = _duration_cache.get(path)
        if cached and cached[0] == mtime:
            return cached[1]
        import cv2
        cap = cv2.VideoCapture(path)
        try:
            fps = cap.get(cv2.CAP_PROP_FPS)
            frames = cap.get(cv2.CAP_PROP_FRAME_COUNT)
        finally:
            cap.release()
        if fps and fps > 0 and frames and frames > 0:
            seconds = frames / fps
            _duration_cache[path] = (mtime, seconds)
            return seconds
    except Exception as exc:
        logger.warning(f"Could not read video length of {path}: {exc!r}")
    return None


async def resolve_video_duration(src: str, fallback=None) -> float:
    """How long the queue should hold this video: its real length + padding, else the fallback."""
    seconds = await asyncio.to_thread(_probe_seconds, _src_to_path(src))
    if seconds:
        total = min(seconds, MAX_VIDEO_SECONDS) + VIDEO_PAD_SECONDS
        logger.debug(f"{src}: real length {seconds:.1f}s -> holding queue for {total:.1f}s")
        return total
    used = fallback or FALLBACK_VIDEO_SECONDS
    logger.info(f"{src}: length unreadable, using fallback {used}s")
    return used


async def play_me(index, scene_index: str, sleep_time=None):
    BASE = "/assets/videos/"
    if scene_index in ("7 131", "7 132", "7 133", "7 1 9", "7 777"):
        ts_pools = {
            "7 131": lambda: _list_folder("TomScott/Where"),
            "7 132": lambda: _list_folder("TomScott/What"),
            "7 133": lambda: _list_folder("TomScott/Welcome"),
            "7 777": lambda: _list_folder("TomScott"),
            "7 1 9": lambda: _list_folder("Outtakes"),
        }
        pool = ts_pools[scene_index]()
        src = random.choice(pool) if pool else None
    else:
        src = BASE + index if index else None

    if src:
        await play_video(src, sleep_time)
