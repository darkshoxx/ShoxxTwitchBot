"""The Twitch chat bot. Start it with `python -m shoxx_twitch_bot.bot.main`, or in OBS."""
from shoxx_twitch_bot.log import setup_logging

# Before any file of the bot is loaded, so that their first messages are already recorded.
setup_logging()
