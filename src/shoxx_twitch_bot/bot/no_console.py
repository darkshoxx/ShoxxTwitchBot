"""
no_console.py

Makes every child process started through `subprocess` windowless on Windows, so
ffmpeg / ffprobe (started by pydub, ffmpeg-python, moviepy, ...) can never pop up a
console window and steal keyboard focus from the game you are playing.

Why a process-wide patch: the bot's Python has no console of its own, so Windows
opens a NEW console window for every console child process unless the caller passes
CREATE_NO_WINDOW. pydub's decoder (audio_segment.py: subprocess.Popen) doesn't.

Usage: `from shoxx_twitch_bot.bot import no_console` as the FIRST import of the bot
(pokemon.py does this).
Importing it installs the patch; it does nothing on non-Windows systems.

LOG_SPAWNS logs one line per child process: command + the file:line that started it.
If a window ever shows up again, that line tells you who did it. Set it to False when happy.
"""

import logging
import os
import subprocess
import sys

logger = logging.getLogger(__name__)

LOG_SPAWNS = False
CREATE_NO_WINDOW = 0x08000000

_ORIGINAL_POPEN = subprocess.Popen
# modules that did `from subprocess import Popen` before we got here
_FROM_IMPORTERS = ("pydub.utils",)


def _log_spawn(args, kwargs):
    cmd = args[0] if args else kwargs.get("args")
    text = cmd if isinstance(cmd, str) else " ".join(str(c) for c in cmd)
    frame = sys._getframe(1)
    while frame and os.path.basename(frame.f_code.co_filename) in ("subprocess.py", "no_console.py"):
        frame = frame.f_back
    where = f"{os.path.basename(frame.f_code.co_filename)}:{frame.f_lineno}" if frame else "?"
    logger.info(f"Child process: {text[:160]} (from {where})")


def make_popen_class(base, windows: bool):
    class NoConsolePopen(base):
        def __init__(self, *args, **kwargs):
            # Respect callers that choose their own creation flags.
            if windows and not kwargs.get("creationflags"):
                kwargs["creationflags"] = CREATE_NO_WINDOW
            if LOG_SPAWNS:
                _log_spawn(args, kwargs)
            super().__init__(*args, **kwargs)

    NoConsolePopen._no_console = True
    return NoConsolePopen


def install(base=None, windows=None):
    """Replace subprocess.Popen (and early `from subprocess import Popen` copies). Idempotent."""
    base = base or _ORIGINAL_POPEN
    windows = (sys.platform == "win32") if windows is None else windows
    if getattr(subprocess.Popen, "_no_console", False):
        return subprocess.Popen
    cls = make_popen_class(base, windows)
    subprocess.Popen = cls          # also used by subprocess.run / check_output / ffmpeg-python
    for name in _FROM_IMPORTERS:
        mod = sys.modules.get(name)
        if mod is not None and getattr(mod, "Popen", None) is _ORIGINAL_POPEN:
            mod.Popen = cls
    return cls


def uninstall():
    subprocess.Popen = _ORIGINAL_POPEN
    for name in _FROM_IMPORTERS:
        mod = sys.modules.get(name)
        if mod is not None and getattr(mod.Popen, "_no_console", False):
            mod.Popen = _ORIGINAL_POPEN


install()
