"""obs_script.py in the repo root: the file OBS loads. It must hand over to the bot."""
from shoxx_twitch_bot.bot import main


def test_obs_script_passes_on_the_bots_two_obs_functions():
    import obs_script
    assert obs_script.script_load is main.script_load
    assert obs_script.script_unload is main.script_unload
