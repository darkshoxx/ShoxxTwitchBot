"""The file OBS loads (Tools > Scripts). It only hands over to the bot in src/.

OBS loads a script from a file path and calls its script_load() and script_unload().
The bot itself is a package (src/shoxx_twitch_bot), so this file makes the package
findable and passes the two functions on.
"""
import os
import sys

_SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "src")
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

from shoxx_twitch_bot.bot.main import script_load, script_unload  # noqa: E402, F401
