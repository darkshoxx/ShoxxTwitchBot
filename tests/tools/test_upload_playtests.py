"""tools/upload_playtests.py: uploading the cut playtests to YouTube.

YouTube, the Google login and ffmpeg are outside services / programs. The fake YouTube
client below records every request; nothing is uploaded anywhere.
"""
import json
import subprocess
import types

import httplib2
import pytest
from googleapiclient.errors import HttpError

from shoxx_twitch_bot.tools import upload_playtests as up

ROW = {"Index": "5", "Game Name": "Slag Run: Reloaded", "Studio": "Dev Co", "Date": "05-09-26", "Video Index": "10"}
CSV_ROW = "5,Slag Run,Dev Co,05-09-26,10,0:10,1:10,True,False"


def http_error(status, text="error"):
    return HttpError(httplib2.Response({"status": str(status)}), text.encode("utf-8"))


# ── fake YouTube ──────────────────────────────────────────────────────────────
class FakeUploadRequest:
    """Each next_chunk() call takes the next step: an exception to raise, or (status, response)."""

    def __init__(self, steps):
        self.steps = list(steps)

    def next_chunk(self):
        step = self.steps.pop(0)
        if isinstance(step, Exception):
            raise step
        return step


class FakeYoutube:
    def __init__(self, upload_steps=None, thumbnail_error=None, playlist_error=None):
        self.upload_steps = upload_steps or [(None, {"id": "vid-1", "status": {"privacyStatus": "private"}})]
        self.thumbnail_error, self.playlist_error = thumbnail_error, playlist_error
        self.inserts, self.thumbnails_set, self.playlist_adds = [], [], []

    def _executable(self, error):
        def execute():
            if error:
                raise error
        return types.SimpleNamespace(execute=execute)

    def videos(self):
        def insert(**kwargs):
            self.inserts.append(kwargs)
            return FakeUploadRequest(self.upload_steps)
        return types.SimpleNamespace(insert=insert)

    def thumbnails(self):
        def set_thumbnail(videoId, media_body):
            self.thumbnails_set.append(videoId)
            return self._executable(self.thumbnail_error)
        return types.SimpleNamespace(set=set_thumbnail)

    def playlistItems(self):
        def insert(part, body):
            self.playlist_adds.append(body["snippet"]["resourceId"]["videoId"])
            return self._executable(self.playlist_error)
        return types.SimpleNamespace(insert=insert)


def progress(fraction):
    return types.SimpleNamespace(progress=lambda: fraction)


@pytest.fixture
def no_wait(monkeypatch):
    waits = []
    monkeypatch.setattr(up.time, "sleep", waits.append)
    return waits


@pytest.fixture
def video(workspace):
    path = workspace.videos / "Slag Run - Dev Co.mp4"
    path.write_bytes(b"video bytes")
    return path


# ── title, description, tags ──────────────────────────────────────────────────
def test_metadata_without_discord_data():
    meta = up.build_metadata(ROW)
    assert meta["title"] == "5 | Slag Run: Reloaded | Playtest | Dev Co"
    assert 'Playtest of "Slag Run: Reloaded" by Dev Co, recorded live on 05 September 2026.' in meta["description"]
    assert "Steam: \n" in meta["description"]
    assert meta["tags"][:2] == ["Slag Run: Reloaded", "Dev Co"]


def test_metadata_with_discord_data():
    record = {"steam_url": "https://store.steampowered.com/app/10/", "ai_declaration": "none",
              "socials": "https://x.test/dev", "feedback": "great start"}
    description = up.build_metadata(ROW, record)["description"]
    assert "Steam: https://store.steampowered.com/app/10/" in description
    assert "Dev's AI Declaration:\nnone" in description
    assert "Dev's socials:\nhttps://x.test/dev" in description
    assert "Feedback given:\ngreat start" in description


def test_metadata_keeps_a_date_it_cannot_read():
    assert "recorded live on someday." in up.build_metadata({**ROW, "Date": "someday"})["description"]


@pytest.mark.critical
def test_youtube_limits_are_applied(capsys):
    meta = up.finalize_metadata({
        "title": "  <Game> " + "x" * 120,
        "description": "<b>bold</b> " + "é" * 4000,
        "tags": ["two words", "a,b", "<tag>", "", *[f"tag number {i:03d}" for i in range(60)]],
    })
    assert len(meta["title"]) == 100 and "<" not in meta["title"] and meta["title"].startswith("Game ")
    assert "truncated" in capsys.readouterr().out
    assert len(meta["description"].encode("utf-8")) <= 5000 and meta["description"].startswith("bbold/b ")
    assert meta["tags"][:3] == ["two words", "ab", "tag"]
    assert sum(len(t) + (2 if " " in t else 0) + 1 for t in meta["tags"]) <= 480
    assert len(meta["tags"]) < 64


# ── thumbnails ────────────────────────────────────────────────────────────────
def test_custom_thumbnail_is_found_by_name_index_or_record(workspace):
    assert up.find_custom_thumbnail("Slag Run - Dev Co", "5") is None
    for name in ("slag run - dev co.JPG", "5.png", "5_Slag Run.jpeg", "55.jpg", "5.txt", "recorded name.jpg"):
        (workspace.thumbs / name).write_bytes(b"")
    found = {name for name in ("Slag Run - Dev Co", "x") for f in [up.find_custom_thumbnail(name, "5")] if f}
    assert found == {"Slag Run - Dev Co", "x"}                         # "x" still matches through the index
    assert up.find_custom_thumbnail("x", "9") is None
    assert up.find_custom_thumbnail("x", "9", saved_as="Recorded Name.png").name == "recorded name.jpg"


def test_newest_custom_thumbnail_wins(workspace):
    import os
    old, new = workspace.thumbs / "5.jpg", workspace.thumbs / "5_better.png"
    old.write_bytes(b"")
    new.write_bytes(b"")
    os.utime(old, (1000, 1000))
    os.utime(new, (2000, 2000))
    assert up.find_custom_thumbnail("x", "5") == new


def test_no_custom_thumbnails_without_the_folder(monkeypatch, workspace):
    monkeypatch.setattr(up, "CUSTOM_THUMBNAILS_DIR", None)
    assert up.find_custom_thumbnail("x", "5") is None
    monkeypatch.setattr(up, "CUSTOM_THUMBNAILS_DIR", workspace.tmp / "missing")
    assert up.find_custom_thumbnail("x", "5") is None


def test_describe_thumbnail(workspace, monkeypatch):
    assert up.describe_thumbnail("Game - Dev", "5").startswith("frame grab at 60s")
    monkeypatch.setattr(up, "FRAME_THUMBNAIL", False)
    assert up.describe_thumbnail("Game - Dev", "5") == "none (YouTube will pick one)"
    (workspace.thumbs / "5.jpg").write_bytes(b"")
    assert up.describe_thumbnail("Game - Dev", "5") == "custom file 5.jpg"


@pytest.fixture
def ffmpeg(monkeypatch):
    """Fake ffmpeg for frame grabs: writes a frame only for the positions listed in .works_at."""
    state = types.SimpleNamespace(commands=[], works_at={"60", "0"})

    def fake_run(cmd, **kwargs):
        state.commands.append(cmd)
        position = cmd[cmd.index("-ss") + 1]
        if position in state.works_at:
            open(cmd[-1], "wb").write(b"frame")

    monkeypatch.setattr(subprocess, "run", fake_run)
    return state


def test_frame_grab_falls_back_to_the_first_frame(ffmpeg, workspace):
    out = workspace.tmp / "thumbnail.jpg"
    ffmpeg.works_at = {"0"}                                  # video shorter than 60 seconds
    assert up.grab_frame(workspace.tmp / "video.mp4", out) is True
    assert [cmd[cmd.index("-ss") + 1] for cmd in ffmpeg.commands] == ["60", "0"]


def test_frame_grab_can_fail(ffmpeg, workspace):
    ffmpeg.works_at = set()
    assert up.grab_frame(workspace.tmp / "video.mp4", workspace.tmp / "thumbnail.jpg") is False


def test_choose_thumbnail_prefers_custom_then_frame_then_nothing(ffmpeg, workspace, video, monkeypatch):
    assert up.choose_thumbnail(video, "5", workspace.tmp) == (workspace.tmp / "thumbnail.jpg",
                                                              "frame grab (no custom thumbnail found)")
    ffmpeg.works_at = set()
    assert up.choose_thumbnail(video, "5", workspace.tmp) == (None, "none")       # the stale frame was removed first
    monkeypatch.setattr(up, "FRAME_THUMBNAIL", False)
    assert up.choose_thumbnail(video, "5", workspace.tmp) == (None, "none")
    custom = workspace.thumbs / "5.jpg"
    custom.write_bytes(b"")
    assert up.choose_thumbnail(video, "5", workspace.tmp) == (custom, "custom file 5.jpg")


# ── login ─────────────────────────────────────────────────────────────────────
def test_client_config():
    config = up.client_config("id-123", "secret-456")["installed"]
    assert config["client_id"] == "id-123" and config["client_secret"] == "secret-456"
    assert config["redirect_uris"] == ["http://localhost"]


def test_scopes_sufficient(monkeypatch):
    assert up.scopes_sufficient(None) is True
    assert up.scopes_sufficient([up.UPLOAD_SCOPE]) is False          # a playlist is configured: full access needed
    assert up.scopes_sufficient([up.FULL_SCOPE]) is True
    monkeypatch.setattr(up, "PLAYLIST_ID", None)
    assert up.scopes_sufficient([up.UPLOAD_SCOPE]) is True
    assert up.scopes_sufficient(["something else"]) is False


class FakeCreds:
    def __init__(self, valid=True, expired=False, refresh_token="r", scopes=None, refresh_error=None):
        self.valid, self.expired, self.refresh_token = valid, expired, refresh_token
        self.scopes = scopes if scopes is not None else [up.FULL_SCOPE]
        self.refresh_error = refresh_error

    def refresh(self, request):
        if self.refresh_error:
            raise self.refresh_error
        self.valid = True

    def to_json(self):
        return '{"token": "made-up"}'


@pytest.fixture
def google(monkeypatch):
    """Fake Google login. .stored is what token.json 'contains'; .flows counts browser logins."""
    state = types.SimpleNamespace(stored=None, flows=[], built=[])

    class FakeFlow:
        @staticmethod
        def from_client_config(config, scopes):
            state.flows.append((config["installed"]["client_id"], scopes))
            return types.SimpleNamespace(run_local_server=lambda port: FakeCreds())

    def fake_build(name, version, credentials):
        state.built.append(credentials)
        return "youtube-service"

    monkeypatch.setattr(up, "Credentials", types.SimpleNamespace(from_authorized_user_file=lambda path: state.stored))
    monkeypatch.setattr(up, "InstalledAppFlow", FakeFlow)
    monkeypatch.setattr(up, "Request", lambda: None)
    monkeypatch.setattr(up, "build", fake_build)
    return state


def test_saved_login_is_reused(google, workspace):
    workspace.token.write_text("{}", encoding="utf-8")
    google.stored = FakeCreds()
    assert up.get_service() == "youtube-service"
    assert google.flows == [] and google.built == [google.stored]
    assert workspace.token.read_text(encoding="utf-8") == "{}"        # untouched


def test_expired_login_is_refreshed(google, workspace):
    workspace.token.write_text("{}", encoding="utf-8")
    google.stored = FakeCreds(valid=False, expired=True)
    up.get_service()
    assert google.flows == []
    assert workspace.token.read_text(encoding="utf-8") == '{"token": "made-up"}'


@pytest.mark.parametrize("stored", [
    None,                                                             # no token.json at all
    "rejected",                                                       # Google no longer accepts the saved login
    "too few permissions",
])
def test_new_browser_login_when_needed(google, workspace, monkeypatch, stored):
    from google.auth.exceptions import RefreshError
    if stored:
        workspace.token.write_text("{}", encoding="utf-8")
        google.stored = (FakeCreds(valid=False, expired=True, refresh_error=RefreshError("invalid_grant"))
                         if stored == "rejected" else FakeCreds(scopes=[up.UPLOAD_SCOPE]))
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "made-up-id")
    monkeypatch.setenv("GOOGLE_SECRET", "made-up-secret")
    assert up.get_service() == "youtube-service"
    assert google.flows == [("made-up-id", up.SCOPES)]
    assert workspace.token.read_text(encoding="utf-8") == '{"token": "made-up"}'


def test_login_without_client_id_stops_the_run(google):
    with pytest.raises(up.StopRun, match="GOOGLE_CLIENT_ID / GOOGLE_SECRET not found"):
        up.get_service()


# ── uploading ─────────────────────────────────────────────────────────────────
META = {"title": "T", "description": "D", "tags": ["a"]}


def test_upload_sends_the_settings_and_reports_progress(video, capsys):
    youtube = FakeYoutube([(progress(0.05), None), (progress(0.5), None), (progress(0.55), None), (None, {"id": "vid-9"})])
    assert up.upload_video(youtube, video, META, "unlisted") == {"id": "vid-9"}
    sent = youtube.inserts[0]
    assert sent["body"]["snippet"] == {"title": "T", "description": "D", "tags": ["a"], "categoryId": "20",
                                       "defaultLanguage": "en", "defaultAudioLanguage": "en"}
    assert sent["body"]["status"]["privacyStatus"] == "unlisted"
    assert sent["body"]["status"]["selfDeclaredMadeForKids"] is False
    assert sent["notifySubscribers"] is False
    assert capsys.readouterr().out.split() == ["5%", "50%"]           # one line per new ten-percent step


@pytest.mark.critical
def test_upload_retries_after_a_short_server_problem(video, no_wait):
    youtube = FakeYoutube([http_error(503), ConnectionError("reset"), (None, {"id": "vid-9"})])
    assert up.upload_video(youtube, video, META, "private") == {"id": "vid-9"}
    assert len(no_wait) == 2


def test_upload_gives_up_after_too_many_retries(video, no_wait):
    with pytest.raises(HttpError):
        up.upload_video(FakeYoutube([http_error(500)] * 10), video, META, "private")
    assert len(no_wait) == up.MAX_RETRIES
    with pytest.raises(ConnectionError):
        up.upload_video(FakeYoutube([ConnectionError("down")] * 10), video, META, "private")


def test_upload_does_not_retry_a_refused_request(video, no_wait):
    with pytest.raises(HttpError):
        up.upload_video(FakeYoutube([http_error(403, "forbidden")]), video, META, "private")
    assert no_wait == []


@pytest.mark.critical
@pytest.mark.parametrize("reason", ["quotaExceeded", "uploadLimitExceeded"])
def test_upload_stops_the_whole_run_when_the_quota_is_used_up(video, no_wait, reason):
    with pytest.raises(up.StopRun, match="quota/upload limit"):
        up.upload_video(FakeYoutube([http_error(403, f'{{"reason": "{reason}"}}')]), video, META, "private")


def test_http_error_text():
    assert up.http_error_text(http_error(400, "bad request")) == "bad request"
    assert "400" in up.http_error_text(HttpError(httplib2.Response({"status": "400"}), b""))


def test_set_thumbnail_and_playlist(workspace, capsys, monkeypatch):
    youtube = FakeYoutube()
    thumb = workspace.tmp / "thumb.jpg"
    thumb.write_bytes(b"small")
    up.set_thumbnail(youtube, "vid-1", thumb)
    up.add_to_playlist(youtube, "vid-1")
    assert youtube.thumbnails_set == ["vid-1"] and youtube.playlist_adds == ["vid-1"]
    assert capsys.readouterr().out == ""
    thumb.write_bytes(b"x" * (2 * 1024 * 1024 + 1))
    up.set_thumbnail(youtube, "vid-1", thumb)
    assert "is over 2 MB" in capsys.readouterr().out


# ── discord data and privacy ──────────────────────────────────────────────────
def test_load_discord_data(workspace, capsys):
    assert up.load_discord_data() == {}
    workspace.data.write_text('{"Game - Dev": {"public": false}}', encoding="utf-8")
    assert up.load_discord_data() == {"Game - Dev": {"public": False}}
    workspace.data.write_text("{broken", encoding="utf-8")
    assert up.load_discord_data() == {}
    assert "could not read discord_data.json" in capsys.readouterr().out


@pytest.mark.critical
@pytest.mark.parametrize("record, privacy", [
    (None, "private"), ({}, "private"),
    ({"public": True}, "public"), ({"steam_url": "x"}, "public"),
    ({"public": False}, "unlisted"),
])
def test_privacy_follows_the_developers_answer(record, privacy):
    assert up.privacy_for(record) == privacy


def test_checklist(capsys):
    up.print_checklist([])
    assert capsys.readouterr().out == ""
    up.print_checklist([("5", "Slag Run", "vid-1")])
    assert "https://studio.youtube.com/video/vid-1/edit" in capsys.readouterr().out


# ── the whole script ──────────────────────────────────────────────────────────
integration = pytest.mark.integration


def uploaded_column(workspace):
    from shoxx_twitch_bot.tools import playtest_editor
    return [row["Uploaded"] for row in playtest_editor.load_csv()[1]]


@pytest.fixture
def service(monkeypatch):
    """main() gets this fake YouTube instead of logging in."""
    youtube = FakeYoutube()
    monkeypatch.setattr(up, "get_service", lambda: youtube)
    return youtube


@integration
@pytest.mark.critical
def test_run_uploads_pending_videos_and_marks_them(workspace, video, service, ffmpeg, argv, capsys):
    workspace.write_csv(CSV_ROW,
                        "6,Not Cut Yet,Dev,05-09-26,10,0:10,1:10,False,False",
                        "7,Already Up,Dev,05-09-26,10,0:10,1:10,True,True",
                        "8,No File,Dev,05-09-26,10,0:10,1:10,True,False")
    workspace.data.write_text(json.dumps({"Slag Run - Dev Co": {"index": "5", "public": False, "feedback": "great start"}}),
                              encoding="utf-8")
    argv()
    assert up.main() == 0
    assert len(service.inserts) == 1
    body = service.inserts[0]["body"]
    assert body["snippet"]["title"] == "5 | Slag Run | Playtest | Dev Co"
    assert "Feedback given:\ngreat start" in body["snippet"]["description"]
    assert body["status"]["privacyStatus"] == "unlisted"              # the developer said no to a public video
    assert uploaded_column(workspace) == ["True", "False", "True", "False"]
    assert service.thumbnails_set == ["vid-1"] and service.playlist_adds == ["vid-1"]
    output = capsys.readouterr().out
    assert "2 video(s) pending." in output
    assert "SKIP  (2/2) [8] No File: No File - Dev.mp4 not found" in output
    assert "Done: 1 processed, 1 skipped, 0 failed." in output
    assert "https://studio.youtube.com/video/vid-1/edit" in output


@integration
def test_run_without_discord_data_uploads_as_private(workspace, video, service, ffmpeg, argv, capsys):
    workspace.write_csv(CSV_ROW)
    (workspace.thumbs / "5.jpg").write_bytes(b"custom thumbnail")
    argv()
    assert up.main() == 0
    assert service.inserts[0]["body"]["status"]["privacyStatus"] == "private"
    output = capsys.readouterr().out
    assert "WARN no Discord data for 'Slag Run - Dev Co'" in output
    assert "thumbnail set (custom file 5.jpg)" in output
    assert ffmpeg.commands == []


@integration
@pytest.mark.critical
def test_dry_run_uploads_and_writes_nothing(workspace, video, argv, monkeypatch, capsys):
    def no_login():
        raise AssertionError("a dry run must not log in")

    monkeypatch.setattr(up, "get_service", no_login)
    workspace.write_csv(CSV_ROW)
    argv("--dry-run")
    assert up.main() == 0
    assert uploaded_column(workspace) == ["False"]
    output = capsys.readouterr().out
    assert "DRY   (1/1) [5] Slag Run: Slag Run - Dev Co.mp4" in output
    assert "privacy: private   discord data: NO (the data file is empty)" in output


@integration
def test_export_metadata_writes_a_text_file(workspace, video, argv):
    workspace.write_csv(CSV_ROW)
    argv("--export-metadata")
    assert up.main() == 0
    text = video.with_suffix(".txt").read_text(encoding="utf-8")
    assert text.startswith("5 | Slag Run | Playtest | Dev Co\n\nPlaytest of")
    assert "Tags: Slag Run, Dev Co, playtest" in text
    assert uploaded_column(workspace) == ["False"]


@integration
def test_limit_stops_after_n_videos(workspace, service, ffmpeg, argv):
    workspace.write_csv(CSV_ROW, "6,Second Game,Dev,05-09-26,10,0:10,1:10,True,False")
    for name in ("Slag Run - Dev Co.mp4", "Second Game - Dev.mp4"):
        (workspace.videos / name).write_bytes(b"video")
    argv("--limit", "1")
    assert up.main() == 0
    assert len(service.inserts) == 1
    assert uploaded_column(workspace) == ["True", "False"]


@integration
def test_run_needs_the_uploaded_column(workspace, argv, capsys):
    workspace.write_csv("5,Slag Run", header="Index,Game Name")
    argv()
    assert up.main() == 1
    assert "No 'Uploaded' column in Timestamps.csv." in capsys.readouterr().out


@integration
def test_run_skips_rows_with_unusable_names(workspace, service, argv, capsys):
    workspace.write_csv("5,1234,Dev Co,05-09-26,10,0:10,1:10,True,False")
    argv()
    assert up.main() == 0
    assert "SKIP  (1/1) [5] 1234" in capsys.readouterr().out
    assert service.inserts == []


@integration
@pytest.mark.parametrize("steps, text", [
    ([http_error(400, "bad metadata")], "FAIL  (1/1) [5] Slag Run: bad metadata"),
    ([ConnectionError("cable unplugged")] * 10, "network error: cable unplugged"),
])
def test_failed_upload_is_reported_and_not_marked(workspace, video, service, argv, no_wait, capsys, steps, text):
    workspace.write_csv(CSV_ROW)
    service.upload_steps = steps
    argv()
    assert up.main() == 1
    assert text in capsys.readouterr().out
    assert uploaded_column(workspace) == ["False"]


@integration
def test_quota_problem_stops_the_run(workspace, video, service, argv, capsys):
    workspace.write_csv(CSV_ROW)
    service.upload_steps = [http_error(403, "quotaExceeded")]
    argv()
    assert up.main() == 1
    assert "STOP  YouTube refused further uploads" in capsys.readouterr().out


@integration
@pytest.mark.critical
def test_thumbnail_or_playlist_problem_does_not_undo_the_upload(workspace, video, service, ffmpeg, argv, capsys):
    workspace.write_csv(CSV_ROW)
    service.thumbnail_error = http_error(403, "no custom thumbnails")
    service.playlist_error = http_error(404, "playlist gone")
    argv()
    assert up.main() == 0
    assert uploaded_column(workspace) == ["True"]
    output = capsys.readouterr().out
    assert "WARN thumbnail failed: no custom thumbnails" in output
    assert "WARN adding to playlist failed: playlist gone" in output


@integration
def test_no_thumbnail_and_no_playlist(workspace, video, service, ffmpeg, argv, monkeypatch, capsys):
    workspace.write_csv(CSV_ROW)
    ffmpeg.works_at = set()
    monkeypatch.setattr(up, "PLAYLIST_ID", None)
    monkeypatch.setattr(up, "CUSTOM_THUMBNAILS_DIR", workspace.tmp / "missing")
    argv()
    assert up.main() == 0
    output = capsys.readouterr().out
    assert "WARN  thumbnail folder not found" in output and "no thumbnail set" in output
    assert service.playlist_adds == []


@integration
def test_locked_csv_after_an_upload_is_reported(workspace, video, service, argv, monkeypatch, capsys):
    workspace.write_csv(CSV_ROW)

    def locked(fieldnames, rows):
        raise PermissionError("open in Excel")

    monkeypatch.setattr(up, "save_csv", locked)
    argv()
    assert up.main() == 1
    output = capsys.readouterr().out
    assert "uploaded, but Timestamps.csv is locked" in output
    assert "https://studio.youtube.com/video/vid-1/edit" in output


@integration
def test_missing_google_libraries_are_explained(workspace, argv, monkeypatch, capsys):
    monkeypatch.setattr(up, "GOOGLE_IMPORT_ERROR", ImportError("No module named 'googleapiclient'"))
    argv()
    assert up.main() == 1
    assert "pip install google-api-python-client" in capsys.readouterr().out
