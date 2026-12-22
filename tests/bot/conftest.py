"""Set-up for the bot tests (run in the `TwitchBot` environment).

The bot's modules do things the moment they are imported: `demo_queue` reads and rewrites
`current_queue.json`. So:

1. While the modules are imported, every write to a file is thrown away.
2. For every test, the runtime files point into a temporary folder, the module state is
   reset, and every call to the outside world (overlay server, Twitch, OBS, the wheel
   program, the browser) is replaced by a recording fake from tests/support.py.
"""
import asyncio
import builtins
import importlib.util
import io
import types

import pytest

from support import FakeHttp, FakeObs, FakeSocketModule

# In the `tools` environment the bot's packages are missing: skip this folder there.
HAVE_BOT_PACKAGES = all(importlib.util.find_spec(name) is not None
                        for name in ("twitchAPI", "WhoDisPokemon", "obswebsocket", "cv2"))
collect_ignore_glob = [] if HAVE_BOT_PACKAGES else ["*.py", "known_bugs/*.py"]

if HAVE_BOT_PACKAGES:
    _real_open = builtins.open

    def _import_time_open(file, mode="r", *args, **kwargs):
        if any(c in mode for c in "wax+"):
            return io.BytesIO() if "b" in mode else io.StringIO()
        return _real_open(file, mode, *args, **kwargs)

    builtins.open = _import_time_open
    try:
        import demo_queue
        import pokemon
        import websocket_module
        import main
    finally:
        builtins.open = _real_open


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch, no_outside_world):
    """Runs around every bot test. Returns the fakes and the temporary paths."""
    # runtime files -> temporary folder
    monkeypatch.setattr(demo_queue, "QUEUE_FILE", str(tmp_path / "current_queue.json"))
    monkeypatch.setattr(demo_queue, "DONE_FILE", str(tmp_path / "done.txt"))
    monkeypatch.setattr(demo_queue, "LABELS_FILE", str(tmp_path / "files.txt"))
    demos = tmp_path / "demos"
    demos.mkdir()
    monkeypatch.setattr(demo_queue, "DEMOS_PATH", demos)
    monkeypatch.setattr(main, "POKE_LOG", str(tmp_path / "pokelog.txt"))
    monkeypatch.setattr(main, "INTERFACE", str(tmp_path / "interface.txt"))
    banfile = tmp_path / "banned_terms.txt"
    banfile.write_text("badword\nworse", encoding="utf-8")
    monkeypatch.setattr(main, "BANFILE", str(banfile))
    monkeypatch.setattr(pokemon, "OUTPUT_QUESTION", str(tmp_path / "question.mp4"))
    monkeypatch.setattr(pokemon, "OUTPUT_ANSWER", str(tmp_path / "answer.mp4"))
    videos = tmp_path / "videos"
    videos.mkdir()
    monkeypatch.setattr(websocket_module, "_ASSET_ROOT", str(videos))

    # module state -> clean
    monkeypatch.setattr(demo_queue, "_queue", [])
    monkeypatch.setattr(demo_queue, "_pending_reply", {})
    monkeypatch.setattr(demo_queue, "_pending_name", {})
    monkeypatch.setattr(demo_queue, "_fuzzy_pending", None)
    monkeypatch.setattr(main, "ABORT", False)
    monkeypatch.setattr(main, "auto_spin", False)
    monkeypatch.setattr(main, "_twitch", None)
    monkeypatch.setattr(main, "BROADCASTER_ID", "broadcaster-1")
    monkeypatch.setattr(main, "MODERATOR_ID", "moderator-1")
    monkeypatch.setattr(main, "stop_event", None)
    monkeypatch.setattr(main, "bot_thread", None)
    monkeypatch.setattr(main, "node_process", None)
    monkeypatch.setattr(main.InheritedBot, "COOLDOWN_DICT", {})
    monkeypatch.setattr(websocket_module, "_video_queue", None)
    monkeypatch.setattr(websocket_module, "_main_loop", None)
    monkeypatch.setattr(websocket_module, "_consumer_task", None)
    monkeypatch.setattr(websocket_module, "_duration_cache", {})

    # the outside world -> recording fakes
    http = FakeHttp()
    import aiohttp
    monkeypatch.setattr(aiohttp, "ClientSession", http.session_class())

    sock = FakeSocketModule()
    monkeypatch.setattr(main, "socket", sock)

    opened_urls = []
    import webbrowser
    monkeypatch.setattr(webbrowser, "open", lambda url, *a, **k: opened_urls.append(url) or True)

    started_files = []
    import os
    monkeypatch.setattr(os, "startfile", lambda path, *a, **k: started_files.append(path), raising=False)

    obs = FakeObs()
    import obswebsocket
    monkeypatch.setattr(obswebsocket, "obsws", obs.cls)

    return types.SimpleNamespace(
        tmp=tmp_path, http=http, socket=sock, opened_urls=opened_urls,
        started_files=started_files, obs=obs, banfile=banfile, demos=demos, videos=videos,
    )


@pytest.fixture
def no_sleep(monkeypatch):
    """Makes asyncio.sleep return at once and records how long the code wanted to sleep."""
    slept = []
    real_sleep = asyncio.sleep

    async def fast_sleep(seconds, *args, **kwargs):
        slept.append(seconds)
        await real_sleep(0)

    monkeypatch.setattr(asyncio, "sleep", fast_sleep)
    return slept
