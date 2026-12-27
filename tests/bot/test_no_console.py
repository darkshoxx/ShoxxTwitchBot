"""no_console.py: child processes must not open a console window on Windows."""
import subprocess
import sys
import types

import pytest

from shoxx_twitch_bot.bot import no_console


class RecordingBase:
    """Stands in for subprocess.Popen: remembers how it was called, starts nothing."""

    def __init__(self, *args, **kwargs):
        self.args, self.kwargs = args, kwargs


@pytest.fixture
def restore_popen():
    """Puts subprocess.Popen back the way it was, whatever a test does to it."""
    before = subprocess.Popen
    yield
    subprocess.Popen = before


def test_importing_the_module_installed_the_patch():
    assert getattr(subprocess.Popen, "_no_console", False) is True


@pytest.mark.critical
def test_window_flag_is_added_on_windows():
    cls = no_console.make_popen_class(RecordingBase, windows=True)
    assert cls(["ffmpeg"]).kwargs == {"creationflags": no_console.CREATE_NO_WINDOW}


def test_callers_own_flags_are_respected():
    cls = no_console.make_popen_class(RecordingBase, windows=True)
    assert cls(["node"], creationflags=0x10).kwargs == {"creationflags": 0x10}


def test_nothing_is_added_on_other_systems():
    cls = no_console.make_popen_class(RecordingBase, windows=False)
    assert cls(["ffmpeg"]).kwargs == {}


@pytest.mark.parametrize("args, kwargs, text", [
    ((["ffmpeg", "-i", "a.mp4"],), {}, "ffmpeg -i a.mp4"),
    (("ffmpeg -version",), {}, "ffmpeg -version"),
    ((), {"args": ["ffprobe", 1]}, "ffprobe 1"),
])
def test_spawn_log(monkeypatch, caplog, args, kwargs, text):
    monkeypatch.setattr(no_console, "LOG_SPAWNS", True)
    cls = no_console.make_popen_class(RecordingBase, windows=False)
    cls(*args, **kwargs)
    (record,) = caplog.records
    assert record.levelname == "INFO"
    assert record.getMessage().startswith(f"Child process: {text} (from ")
    assert "test_no_console.py:" in record.getMessage()


def test_install_twice_changes_nothing(restore_popen):
    current = subprocess.Popen
    assert no_console.install() is current
    assert subprocess.Popen is current


def test_uninstall_and_install_again(restore_popen, monkeypatch):
    # a module that copied Popen before the patch, like pydub.utils does
    early = types.ModuleType("pydub.utils")
    monkeypatch.setitem(sys.modules, "pydub.utils", early)
    early.Popen = subprocess.Popen

    no_console.uninstall()
    assert subprocess.Popen is no_console._ORIGINAL_POPEN
    assert early.Popen is no_console._ORIGINAL_POPEN

    cls = no_console.install(windows=True)
    assert subprocess.Popen is cls and early.Popen is cls
    assert cls._no_console is True


@pytest.mark.integration
def test_a_real_child_process_still_runs():
    result = subprocess.run([sys.executable, "-c", "print('hello')"], capture_output=True, text=True)
    assert result.returncode == 0 and result.stdout.strip() == "hello"
