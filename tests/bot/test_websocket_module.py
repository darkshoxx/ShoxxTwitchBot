"""websocket_module.py: overlay events, the video queue, video lengths and the OBS calls."""
import asyncio
import os
import threading

import pytest

from shoxx_twitch_bot.bot import websocket_module as wm
from support import run


def make_video(path, frames=20, fps=10.0):
    """Write a real, tiny mp4 with OpenCV. Its length is frames / fps seconds."""
    import cv2
    import numpy as np
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (64, 48))
    if not writer.isOpened():
        pytest.skip("this OpenCV build cannot write mp4 files")
    for _ in range(frames):
        writer.write(np.zeros((48, 64, 3), dtype=np.uint8))
    writer.release()


# ── overlay events ────────────────────────────────────────────────────────────
def test_overlay_event_is_posted_to_the_server(isolated):
    run(wm.push_overlay_event({"type": "spin", "user": "alice"}))
    assert isolated.http.calls == [("POST", "http://localhost:3000/event", {"type": "spin", "user": "alice"})]


def test_overlay_event_survives_a_server_that_is_down(isolated):
    isolated.http.fail = True
    run(wm.push_overlay_event({"type": "spin"}))          # must not raise


# ── putting things in the video queue ─────────────────────────────────────────
def test_nothing_is_queued_before_the_queue_is_started():
    run(wm.play_video("/assets/videos/a.mp4", 5))         # must not raise
    assert wm._video_queue is None


def test_enqueue_on_the_main_loop():
    async def scenario():
        wm._video_queue = asyncio.Queue()
        wm._main_loop = asyncio.get_running_loop()
        await wm.play_video("/assets/videos/a.mp4", 5)
        await wm.queue_pokemon(25)
        return [wm._video_queue.get_nowait(), wm._video_queue.get_nowait()]

    assert run(scenario()) == [{"type": "video", "src": "/assets/videos/a.mp4", "duration": 5},
                               {"type": "pokemon", "dex": 25}]


def test_enqueue_from_another_thread():
    async def scenario():
        wm._video_queue = asyncio.Queue()
        wm._main_loop = asyncio.get_running_loop()
        thread = threading.Thread(target=wm._enqueue_payload, args=({"type": "video", "src": "x"},))
        thread.start()
        thread.join()
        return await asyncio.wait_for(wm._video_queue.get(), timeout=2)

    assert run(scenario()) == {"type": "video", "src": "x"}


# ── folders and paths ─────────────────────────────────────────────────────────
def test_list_folder(isolated):
    folder = isolated.videos / "TomScott" / "Where"
    folder.mkdir(parents=True)
    for name in ("b.mp4", "a.MP4", "notes.txt"):
        (folder / name).write_bytes(b"")
    assert wm._list_folder("TomScott/Where") == ["/assets/videos/TomScott/Where/a.MP4",
                                                 "/assets/videos/TomScott/Where/b.mp4"]
    assert wm._list_folder("Missing") == []


def test_src_to_path(isolated):
    path = wm._src_to_path("/assets/videos/Loom/my%20open.mp4")
    assert path == os.path.join(str(isolated.videos), "Loom", "my open.mp4")


# ── video length ──────────────────────────────────────────────────────────────
def test_length_of_a_real_video_is_read_and_remembered(isolated):
    video = isolated.videos / "clip.mp4"
    make_video(video, frames=20, fps=10.0)
    assert wm._probe_seconds(str(video)) == pytest.approx(2.0, abs=0.2)
    assert str(video) in wm._duration_cache
    wm._duration_cache[str(video)] = (os.path.getmtime(video), 99.0)
    assert wm._probe_seconds(str(video)) == 99.0          # second time: answer comes from the cache


def test_length_of_a_missing_or_broken_file_is_unknown(isolated):
    assert wm._probe_seconds(str(isolated.videos / "missing.mp4")) is None
    broken = isolated.videos / "broken.mp4"
    broken.write_bytes(b"this is not a video")
    assert wm._probe_seconds(str(broken)) is None


@pytest.mark.critical
def test_queue_holds_a_video_for_its_real_length_plus_padding(isolated):
    make_video(isolated.videos / "clip.mp4", frames=20, fps=10.0)
    seconds = run(wm.resolve_video_duration("/assets/videos/clip.mp4", fallback=10))
    assert seconds == pytest.approx(2.0 + wm.VIDEO_PAD_SECONDS, abs=0.2)


def test_very_long_videos_are_capped(monkeypatch):
    monkeypatch.setattr(wm, "_probe_seconds", lambda path: 5000.0)
    assert run(wm.resolve_video_duration("/assets/videos/x.mp4")) == wm.MAX_VIDEO_SECONDS + wm.VIDEO_PAD_SECONDS


def test_unreadable_video_uses_the_fallback():
    assert run(wm.resolve_video_duration("/assets/videos/missing.mp4", fallback=7)) == 7
    assert run(wm.resolve_video_duration("/assets/videos/missing.mp4")) == wm.FALLBACK_VIDEO_SECONDS


# ── play_me ───────────────────────────────────────────────────────────────────
@pytest.fixture
def queued(monkeypatch):
    calls = []

    async def fake_play_video(src, duration=None):
        calls.append((src, duration))

    monkeypatch.setattr(wm, "play_video", fake_play_video)
    return calls


def test_play_me_with_a_song_file(queued):
    run(wm.play_me("OOT/ZelLul.mp4", wm.SCENE_DICT["oot"], sleep_time=10))
    assert queued == [("/assets/videos/OOT/ZelLul.mp4", 10)]


def test_play_me_without_a_file_plays_nothing(queued):
    run(wm.play_me(None, wm.SCENE_DICT["oot"], sleep_time=10))
    assert queued == []


@pytest.mark.parametrize("scene, folder", [
    ("where", "TomScott/Where"), ("what", "TomScott/What"), ("welcome", "TomScott/Welcome"),
    ("tomscott", "TomScott"), ("outtake", "Outtakes"),
])
def test_play_me_picks_a_random_clip_from_the_folder(isolated, queued, scene, folder):
    target = isolated.videos.joinpath(*folder.split("/"))
    target.mkdir(parents=True)
    (target / "one.mp4").write_bytes(b"")
    (target / "two.mp4").write_bytes(b"")
    run(wm.play_me(None, wm.SCENE_DICT[scene], sleep_time=5))
    assert len(queued) == 1
    assert queued[0][0] in (f"/assets/videos/{folder}/one.mp4", f"/assets/videos/{folder}/two.mp4")
    assert queued[0][1] == 5


def test_play_me_with_an_empty_clip_folder_plays_nothing(queued):
    run(wm.play_me(None, wm.SCENE_DICT["where"], sleep_time=5))
    assert queued == []


# ── OBS ───────────────────────────────────────────────────────────────────────
BUTTON = ("PressInputPropertiesButton", {"inputName": "BGRemoved Facecam", "propertyName": "activate"})


def presses(isolated):
    return [request for request in isolated.obs.requests if request == BUTTON]


@pytest.mark.critical
def test_a_webcam_that_is_on_is_switched_off_and_on_again(isolated, no_sleep):
    run(wm.toggle_webcam_active())
    assert len(presses(isolated)) == 2
    assert isolated.obs.webcam_active is True
    assert isolated.obs.disconnected == 1


@pytest.mark.critical
def test_a_webcam_that_is_off_is_switched_on_with_one_press(isolated, no_sleep):
    isolated.obs.webcam_active = False
    run(wm.toggle_webcam_active())
    assert len(presses(isolated)) == 1
    assert isolated.obs.webcam_active is True


def test_webcam_state_is_asked_for_by_name(isolated, no_sleep):
    run(wm.toggle_webcam_active())
    assert isolated.obs.requests[0] == ("GetInputSettings", {"inputName": "BGRemoved Facecam"})


def test_webcam_without_a_stored_state_counts_as_on(isolated, no_sleep):
    isolated.obs.webcam_active = None
    run(wm.toggle_webcam_active())
    assert len(presses(isolated)) == 2


def test_webcam_still_off_after_the_restart_gets_one_more_press(isolated, no_sleep, caplog):
    isolated.obs.webcam_active = False
    isolated.obs.button_works = False
    run(wm.toggle_webcam_active())
    assert len(presses(isolated)) == 2
    assert [record.levelname for record in caplog.records if "still off" in record.getMessage()] == ["WARNING"]
    assert isolated.obs.disconnected == 1


def test_webcam_toggle_survives_obs_not_running(isolated, no_sleep):
    isolated.obs.fail_connect = True
    run(wm.toggle_webcam_active())                        # must not raise
    assert isolated.obs.requests == []
