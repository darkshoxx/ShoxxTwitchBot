"""demo_tools/playtest_editor.py: cutting playtests out of VODs with ffmpeg.

ffmpeg and ffprobe are outside programs: they are replaced by a fake that records the
command line and, for ffmpeg, writes a small output file.
"""
import json
import subprocess
import types
from fractions import Fraction
from pathlib import Path

import pytest

from shoxx_twitch_bot.tools import playtest_editor as pe

PROBE_OK = {
    "streams": [{"codec_type": "video", "width": 1920, "height": 1080, "r_frame_rate": "60/1"},
                {"codec_type": "audio"}],
    "format": {"duration": "12.5"},
}


@pytest.fixture
def tools(monkeypatch):
    """Fake ffprobe / ffmpeg. Returns the recorder; set .ffmpeg_code to make ffmpeg fail."""
    state = types.SimpleNamespace(commands=[], probe=PROBE_OK, probe_code=0, ffmpeg_code=0)

    def fake_run(cmd, **kwargs):
        state.commands.append(cmd)
        if cmd[0] == pe.FFPROBE:
            return types.SimpleNamespace(returncode=state.probe_code, stdout=json.dumps(state.probe), stderr="probe error")
        if state.ffmpeg_code == 0:
            Path(cmd[-1]).write_bytes(b"cut video")
        return types.SimpleNamespace(returncode=state.ffmpeg_code, stdout="", stderr="ffmpeg error text")

    monkeypatch.setattr(subprocess, "run", fake_run)
    monkeypatch.setattr(pe.shutil, "which", lambda tool: f"C:/fake/{tool}.exe")
    state.ffmpeg = lambda: [c for c in state.commands if c[0] == pe.FFMPEG]
    return state


# ── small helpers ─────────────────────────────────────────────────────────────
@pytest.mark.parametrize("value, expected", [("True", True), (" true ", True), ("TRUE", True),
                                             ("False", False), ("", False), (None, False), ("yes", False)])
def test_is_true(value, expected):
    assert pe.is_true(value) is expected


@pytest.mark.parametrize("value, seconds", [("34", 34), ("14:34", 874), ("1:14:34", 4474), (" 0:05.5 ", 5.5)])
def test_parse_time(value, seconds):
    assert pe.parse_time(value) == seconds


def test_parse_time_rejects_text():
    with pytest.raises(ValueError):
        pe.parse_time("soon")


@pytest.mark.parametrize("name, cleaned", [
    ("Slag Run 2: Reloaded!", "Slag Run Reloaded"),
    ("  many   spaces ", "many spaces"),
    ("Pokémon", "Pokémon"),
    ("1234", ""),
])
def test_clean_name(name, cleaned):
    assert pe.clean_name(name) == cleaned


def test_output_filename():
    assert pe.output_filename({"Game Name": "Slag Run 2", "Studio": "Dev & Co."}) == "Slag Run - Dev Co.mp4"


@pytest.mark.parametrize("game, studio", [("1234", "Studio"), ("Game", "!!!")])
def test_output_filename_needs_letters_in_both_names(game, studio):
    with pytest.raises(ValueError, match="empty after cleaning"):
        pe.output_filename({"Game Name": game, "Studio": studio})


# ── finding the VOD ───────────────────────────────────────────────────────────
def test_find_vod(workspace):
    for name in ("10 B P 13-10-26.mp4", "11 P 14-10-26.mp4", "10 notes.txt", "holiday.mp4"):
        (workspace.vods / name).write_bytes(b"")
    assert pe.find_vod(10, "13-10-26").name == "10 B P 13-10-26.mp4"
    assert pe.find_vod(11, "14-10-26").name == "11 P 14-10-26.mp4"


@pytest.mark.parametrize("files, message", [
    ([], "no VOD with index 10"),
    (["10 P 13-10-26.mp4", "10 B P 14-10-26.mp4"], "multiple VODs with index 10"),
    (["10 P 12-10-26.mp4"], "date in filename is 12-10-26, CSV says 13-10-26"),
    (["10 B 13-10-26.mp4"], "no 'P' flag in filename"),
])
def test_find_vod_problems(workspace, files, message):
    for name in files:
        (workspace.vods / name).write_bytes(b"")
    with pytest.raises(LookupError, match=message):
        pe.find_vod(10, "13-10-26")


# ── ffprobe ───────────────────────────────────────────────────────────────────
def test_probe_reads_size_speed_length_and_sound(tools):
    info = pe.probe(Path("a.mp4"))
    assert info == {"width": 1920, "height": 1080, "fps": Fraction(60), "duration": 12.5, "has_audio": True}
    assert tools.commands[0][0] == "ffprobe" and tools.commands[0][-1] == "a.mp4"


def test_probe_remembers_its_answer(tools):
    pe.probe(Path("a.mp4"))
    pe.probe(Path("a.mp4"))
    assert len(tools.commands) == 1


@pytest.mark.parametrize("rate", ["0/0", "abc", "1000/1", "1/2"])
def test_probe_uses_60_fps_for_a_nonsense_frame_rate(tools, rate):
    tools.probe = {"streams": [{"codec_type": "video", "width": 2, "height": 2, "r_frame_rate": rate}], "format": {}}
    info = pe.probe(Path("b.mp4"))
    assert info["fps"] == 60 and info["has_audio"] is False and info["duration"] == 0.0


def test_probe_problems(tools, monkeypatch):
    tools.probe_code = 1
    with pytest.raises(ValueError, match="ffprobe failed for c.mp4: probe error"):
        pe.probe(Path("c.mp4"))
    tools.probe_code = 0
    tools.probe = {"streams": [{"codec_type": "audio"}], "format": {}}
    with pytest.raises(ValueError, match="d.mp4 has no video stream"):
        pe.probe(Path("d.mp4"))

    def missing(cmd, **kwargs):
        raise OSError("not installed")

    monkeypatch.setattr(subprocess, "run", missing)
    with pytest.raises(ValueError, match="could not run 'ffprobe'"):
        pe.probe(Path("e.mp4"))


# ── ffmpeg command lines ──────────────────────────────────────────────────────
def test_simple_cut_copies_the_streams(monkeypatch):
    monkeypatch.setattr(pe, "USE_INTRO", False)
    monkeypatch.setattr(pe, "USE_OUTRO", False)
    cmd = pe.build_ffmpeg_cmd(Path("in.mp4"), 10, 25.5, Path("out.mp4"))
    assert cmd == ["ffmpeg", "-hide_banner", "-y", "-ss", "10.000", "-i", "in.mp4", "-t", "15.500",
                   "-c", "copy", "-avoid_negative_ts", "make_zero", "-movflags", "+faststart", "out.mp4"]


def test_simple_cut_can_reencode(monkeypatch):
    monkeypatch.setattr(pe, "REENCODE", True)
    cmd = pe.build_simple_cmd(Path("in.mp4"), 0, 5, Path("out.mp4"))
    assert "libx264" in cmd and "aac" in cmd and "copy" not in cmd


@pytest.mark.critical
def test_cut_with_intro_and_outro(tools, workspace):
    cmd = pe.build_ffmpeg_cmd(Path("vod.mp4"), 100, 160, Path("out.mp4"))
    inputs = [cmd[i + 1] for i, part in enumerate(cmd) if part == "-i"]
    assert inputs == [str(workspace.intro), "vod.mp4", str(workspace.outro)]
    assert cmd[cmd.index("vod.mp4") - 5:cmd.index("vod.mp4") - 1] == ["-ss", "100.000", "-t", "60.000"]
    filters = cmd[cmd.index("-filter_complex") + 1]
    # intro is 12.5s long: first dissolve starts half a second before its end,
    # the second one after the 60s cut, again minus the half second of overlap
    assert "xfade=transition=fade:duration=0.5:offset=12.000[v_trans1]" in filters
    assert "xfade=transition=fade:duration=0.5:offset=71.500[v]" in filters
    assert filters.count("acrossfade=d=0.5") == 2
    assert "scale=1920:1080" in filters and "fps=60" in filters
    assert cmd[-1] == "out.mp4" and cmd[cmd.index("-map") + 1] == "[v]"


def test_silence_is_added_for_a_part_without_sound(tools, monkeypatch):
    tools.probe = {"streams": [{"codec_type": "video", "width": 1280, "height": 720, "r_frame_rate": "30/1"}],
                   "format": {"duration": "4"}}
    monkeypatch.setattr(pe, "USE_OUTRO", False)
    filters = pe.build_concat_cmd(Path("vod.mp4"), 0, 10, Path("out.mp4"))
    text = filters[filters.index("-filter_complex") + 1]
    assert "anullsrc=r=48000:cl=stereo,atrim=duration=4.000" in text       # the intro
    assert "anullsrc=r=48000:cl=stereo,atrim=duration=10.000" in text      # the cut
    assert "offset=3.500[v]" in text


def test_concat_with_a_single_part(tools, monkeypatch):
    monkeypatch.setattr(pe, "USE_INTRO", False)
    monkeypatch.setattr(pe, "USE_OUTRO", False)
    cmd = pe.build_concat_cmd(Path("vod.mp4"), 0, 10, Path("out.mp4"))
    text = cmd[cmd.index("-filter_complex") + 1]
    assert "[v0]copy[v];[a0]anull[a]" in text and "xfade" not in text


# ── the CSV file ──────────────────────────────────────────────────────────────
def test_csv_round_trip(workspace):
    workspace.csv.write_bytes("\ufeffIndex, Game Name , Studio\n1, Slag Run,Dev\n".encode("utf-8"))
    fieldnames, rows = pe.load_csv()
    assert fieldnames == ["Index", "Game Name", "Studio"]
    assert rows == [{"Index": "1", "Game Name": "Slag Run", "Studio": "Dev"}]
    rows[0]["Studio"] = "New Dev"
    pe.save_csv(fieldnames, rows)
    assert workspace.csv.read_text(encoding="utf-8").splitlines() == ["Index,Game Name,Studio", "1,Slag Run,New Dev"]
    assert not workspace.csv.with_suffix(".csv.tmp").exists()


# ── the whole script ──────────────────────────────────────────────────────────
integration = pytest.mark.integration
ROW = "1,Slag Run,Dev Co,13-10-26,10,0:10,1:10,False,False"


def processed_column(workspace):
    return [row["Processed"] for row in pe.load_csv()[1]]


@integration
@pytest.mark.critical
def test_run_cuts_pending_rows_and_marks_them_processed(workspace, tools, argv, capsys):
    workspace.write_csv(ROW, "2,Done Game,Dev,13-10-26,10,0:10,1:10,True,False", "None,Mishap,Dev,13-10-26,10,0:10,1:10,False,False")
    (workspace.vods / "10 P 13-10-26.mp4").write_bytes(b"vod")
    argv()
    assert pe.main() == 0
    assert (workspace.videos / "Slag Run - Dev Co.mp4").read_bytes() == b"cut video"
    assert not (workspace.videos / "Slag Run - Dev Co.part.mp4").exists()
    assert processed_column(workspace) == ["True", "True", "False"]
    assert len(tools.ffmpeg()) == 1                           # the processed row and the "None" row are left alone
    assert "Done: 1 cut, 0 skipped, 0 failed." in capsys.readouterr().out


@integration
def test_dry_run_changes_nothing(workspace, tools, argv, capsys):
    workspace.write_csv(ROW)
    (workspace.vods / "10 P 13-10-26.mp4").write_bytes(b"vod")
    argv("--dry-run")
    assert pe.main() == 0
    assert tools.ffmpeg() == []
    assert processed_column(workspace) == ["False"]
    assert "DRY   [1] Slag Run: 10 P 13-10-26.mp4 -> Slag Run - Dev Co.mp4" in capsys.readouterr().out


@integration
@pytest.mark.critical
def test_failed_cut_is_not_marked_processed(workspace, tools, argv, capsys):
    workspace.write_csv(ROW)
    (workspace.vods / "10 P 13-10-26.mp4").write_bytes(b"vod")
    tools.ffmpeg_code = 1
    argv()
    assert pe.main() == 1
    assert processed_column(workspace) == ["False"]
    assert list(workspace.videos.glob("*.mp4")) == []
    assert "FAIL  [1] Slag Run: ffmpeg exited with 1" in capsys.readouterr().out


@integration
@pytest.mark.parametrize("row, vod, reason", [
    ("1,Slag Run,Dev Co,13-10-26,10,1:10,0:10,False,False", "10 P 13-10-26.mp4", "OUT (0:10) is not after IN (1:10)"),
    (ROW, None, "no VOD with index 10"),
    ("1,1234,Dev Co,13-10-26,10,0:10,1:10,False,False", "10 P 13-10-26.mp4", "empty after cleaning"),
])
def test_rows_that_cannot_be_cut_are_skipped(workspace, tools, argv, capsys, row, vod, reason):
    workspace.write_csv(row)
    if vod:
        (workspace.vods / vod).write_bytes(b"vod")
    argv()
    assert pe.main() == 0
    output = capsys.readouterr().out
    assert "SKIP" in output and reason in output
    assert "Done: 0 cut, 1 skipped, 0 failed." in output
    assert tools.ffmpeg() == []


@integration
@pytest.mark.critical
def test_existing_output_is_never_overwritten(workspace, tools, argv, capsys):
    workspace.write_csv(ROW)
    (workspace.vods / "10 P 13-10-26.mp4").write_bytes(b"vod")
    existing = workspace.videos / "Slag Run - Dev Co.mp4"
    existing.write_bytes(b"earlier cut")
    argv()
    assert pe.main() == 0
    assert existing.read_bytes() == b"earlier cut"
    assert "output already exists" in capsys.readouterr().out


@integration
def test_run_stops_when_ffmpeg_is_not_installed(workspace, tools, argv, monkeypatch, capsys):
    monkeypatch.setattr(pe.shutil, "which", lambda tool: None)
    argv()
    assert pe.main() == 1
    assert "'ffprobe' not found" in capsys.readouterr().out


@integration
def test_run_stops_when_the_intro_is_missing(workspace, tools, argv, capsys):
    workspace.intro.unlink()
    argv()
    assert pe.main() == 1
    assert "Asset not found" in capsys.readouterr().out


@integration
def test_run_warns_when_the_csv_is_locked(workspace, tools, argv, monkeypatch, capsys):
    workspace.write_csv(ROW)
    (workspace.vods / "10 P 13-10-26.mp4").write_bytes(b"vod")

    def locked(fieldnames, rows):
        raise PermissionError("open in Excel")

    monkeypatch.setattr(pe, "save_csv", locked)
    argv()
    assert pe.main() == 1
    assert (workspace.videos / "Slag Run - Dev Co.mp4").exists()      # the cut itself succeeded
    assert "Timestamps.csv is locked" in capsys.readouterr().out
