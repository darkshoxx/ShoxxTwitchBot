"""demo_tools/make_thumbnails.py: Steam images become 1280x720 YouTube thumbnails.

Pillow and numpy do the real work here; only the folders are temporary.
"""
import os

import pytest
from PIL import Image

from shoxx_twitch_bot.tools import make_thumbnails as mt


def steam_image(path, size=(460, 215), colour=(200, 30, 30)):
    Image.new("RGB", size, colour).save(path)
    return path


def test_mix():
    assert mt.mix((0, 0, 0), (100, 200, 50), 0.5) == (50, 100, 25)
    assert mt.mix((10, 10, 10), (20, 20, 20), 0) == (10, 10, 10)


def test_hex_grid_has_the_requested_size_and_is_not_plain():
    grid = mt.hex_grid(160, 90)
    assert grid.size == (160, 90)
    assert len(grid.getcolors(maxcolors=100000)) > 10


def test_backdrop_and_accent_lines():
    canvas = mt.backdrop()
    assert canvas.size == (1280, 720) and canvas.mode == "RGB"
    top_before = canvas.getpixel((640, 0))
    mt.accent_lines(canvas)
    assert canvas.getpixel((640, 0)) != top_before
    assert canvas.getpixel((640, 0)) == pytest.approx(mt.CYAN, abs=3)        # cyan in the middle of the line
    assert canvas.getpixel((640, 719)) == pytest.approx(mt.CYAN, abs=3)
    assert canvas.getpixel((0, 0)) == pytest.approx(mt.PURPLE, abs=3)        # purple at the sides


@pytest.mark.critical
def test_wide_steam_image_becomes_a_full_size_thumbnail(workspace):
    src = steam_image(workspace.raw / "1.jpg")
    dst = workspace.thumbs / "1.jpg"
    note = mt.make_thumbnail(src, dst)
    assert note.startswith("460x215 -> 1280x720, ")
    with Image.open(dst) as result:
        assert result.size == (1280, 720) and result.format == "JPEG"
        r, g, b = result.getpixel((640, 360))              # the red image fills the middle
        assert r > 150 and g < 90 and b < 90
        r, g, b = result.getpixel((640, 30))               # the bar above it is backdrop, not red
        assert not (r > 150 and g < 90 and b < 90)
    assert dst.stat().st_size <= mt.MAX_BYTES


def test_tall_image_is_cropped(workspace):
    src = steam_image(workspace.raw / "tall.png", size=(400, 400))
    dst = workspace.thumbs / "out" / "tall.jpg"            # the folder is created when missing
    assert "(cropped)" in mt.make_thumbnail(src, dst)
    with Image.open(dst) as result:
        assert result.size == (1280, 720)


def test_quality_is_lowered_until_the_file_is_small_enough(workspace, monkeypatch):
    src = steam_image(workspace.raw / "1.jpg")
    dst = workspace.thumbs / "1.jpg"
    monkeypatch.setattr(mt, "MAX_BYTES", 1)                # impossible limit: stops at the lowest quality
    qualities = []
    real_save = Image.Image.save

    def recording_save(self, fp, format=None, **params):
        qualities.append(params.get("quality"))
        return real_save(self, fp, format, **params)

    monkeypatch.setattr(Image.Image, "save", recording_save)
    mt.make_thumbnail(src, dst)
    assert qualities == [92, 86, 80, 74, 68, 62, 56]


# ── the whole script (the drawing itself is replaced by a quick stand-in) ─────
@pytest.fixture
def quick(monkeypatch):
    made = []

    def fake_make_thumbnail(src, dst):
        if src.read_bytes() == b"broken":
            raise OSError("cannot identify image file")
        dst.write_bytes(b"thumbnail")
        made.append(src.name)
        return "ok"

    monkeypatch.setattr(mt, "make_thumbnail", fake_make_thumbnail)
    return made


def test_run_makes_new_thumbnails_and_skips_finished_ones(workspace, quick, argv, capsys):
    for name in ("1.jpg", "2.PNG", "3.webp", "notes.txt"):
        (workspace.raw / name).write_bytes(b"image")
    (workspace.thumbs / "1.jpg").write_bytes(b"old thumbnail")
    newer = (workspace.raw / "1.jpg").stat().st_mtime + 10
    os.utime(workspace.thumbs / "1.jpg", (newer, newer))
    argv()
    assert mt.main() == 0
    assert quick == ["2.PNG", "3.webp"]
    assert (workspace.thumbs / "1.jpg").read_bytes() == b"old thumbnail"
    assert "Done: 2 made, 1 already up to date." in capsys.readouterr().out


def test_run_redoes_a_thumbnail_older_than_its_source(workspace, quick, argv):
    (workspace.raw / "1.jpg").write_bytes(b"image")
    (workspace.thumbs / "1.jpg").write_bytes(b"old thumbnail")
    older = (workspace.raw / "1.jpg").stat().st_mtime - 10
    os.utime(workspace.thumbs / "1.jpg", (older, older))
    argv()
    mt.main()
    assert quick == ["1.jpg"]


def test_force_and_only(workspace, quick, argv):
    for name in ("Slag Run.jpg", "Other.jpg"):
        (workspace.raw / name).write_bytes(b"image")
        (workspace.thumbs / name).write_bytes(b"old")
        newer = (workspace.raw / name).stat().st_mtime + 10
        os.utime(workspace.thumbs / name, (newer, newer))
    argv("--force", "--only", "slag")
    assert mt.main() == 0
    assert quick == ["Slag Run.jpg"]


def test_run_reports_an_image_that_cannot_be_read(workspace, quick, argv, capsys):
    (workspace.raw / "bad.jpg").write_bytes(b"broken")
    (workspace.raw / "good.jpg").write_bytes(b"image")
    argv()
    assert mt.main() == 0
    output = capsys.readouterr().out
    assert "FAIL  bad.jpg: cannot identify image file" in output
    assert "Done: 1 made" in output


def test_run_without_the_raw_folder(workspace, argv, monkeypatch, capsys):
    monkeypatch.setattr(mt, "RAW_THUMBS_DIR", workspace.tmp / "missing")
    argv()
    assert mt.main() == 1
    assert "Raw folder not found" in capsys.readouterr().out


@pytest.mark.integration
def test_run_with_a_real_image(workspace, argv):
    steam_image(workspace.raw / "7.png")
    argv()
    assert mt.main() == 0
    with Image.open(workspace.thumbs / "7.jpg") as result:
        assert result.size == (1280, 720)
