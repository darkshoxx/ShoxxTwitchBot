"""KNOWN BUGS in the bot.

Every test here PASSES today, because it pins down the behaviour as it is now, and that
behaviour is wrong. Each test says what happens now and what should happen instead.
The bugs are fixed in task 8 of the review. When a bug is fixed, its test here fails:
that is the signal to move the test to the normal tests and turn it around.

These tests are part of the normal run. Leave them out with:  -m "not known_bug"
"""
import pytest

from shoxx_twitch_bot.bot import demo_queue as dq
from shoxx_twitch_bot.bot import main
from support import FakeBot, FakeMessage, run


@pytest.fixture
def queued_pokemon(monkeypatch):
    calls = []

    async def fake_queue_pokemon(dex):
        calls.append(dex)

    monkeypatch.setattr(main, "queue_pokemon", fake_queue_pokemon)
    return calls


def test_kb01_last_pokemon_of_every_generation_is_never_picked():
    """NOW: random_pokemon(1, 151) picks from 1..150, the upper end is left out.
    CORRECT: 151 (Mew) can be picked too. The same holds for every generation."""
    picks = {main.random_pokemon(1, 4) for _ in range(300)}
    assert picks == {1, 2, 3}                # 4 never comes up


def test_kb02_pokemon_1025_cannot_be_requested(queued_pokemon):
    """NOW: "pokemon 1025" is treated as out of range and replaced by a random one from 1..1024.
    CORRECT: 1025 (Pecharunt) is the last Pokémon in the table and should be shown."""
    for _ in range(30):
        run(main.check_message_for_pokemon(FakeMessage("pokemon 1025")))
    assert 1025 not in queued_pokemon
    assert all(1 <= dex <= 1024 for dex in queued_pokemon)


def test_kb03_unknown_generation_crashes_the_message_handler(queued_pokemon, text="pokemon gen0"):
    """NOW: "pokemon gen0" raises KeyError. In the bot, the rest of the handling of that
    message is skipped (queue commands, the chat overlay).
    CORRECT: an unknown generation gives a random Pokémon, like any other unusable word."""
    with pytest.raises(KeyError):
        run(main.check_message_for_pokemon(FakeMessage(text)))
    assert queued_pokemon == []


def test_kb04_pokemon_type_without_results_crashes(queued_pokemon, monkeypatch):
    """NOW: if the type list comes back empty (PokéAPI down, or the type "shadow" which has
    no Pokémon), "pokemon shadow" raises ValueError.
    CORRECT: fall back to a random Pokémon."""
    async def empty_list(poke_type):
        return []

    monkeypatch.setattr(main, "get_pokemon_type_list", empty_list)
    with pytest.raises(ValueError):
        run(main.check_message_for_pokemon(FakeMessage("pokemon shadow")))
    assert queued_pokemon == []


def test_kb05_spam_with_the_channel_name_in_front_is_not_detected():
    """NOW: the list BAD_WITH_APPENDAGE ("darkshoxx" + spam phrase) can never match, because
    the message is cut to 11 characters before it is compared with the 20-character entries.
    CORRECT: "@darkshoxx Best viewers ..." is detected like "Best viewers ..."."""
    assert main.check_for_best_viewers("Best viewers for your stream, cheap") is True
    assert main.check_for_best_viewers("@darkshoxx Best viewers for your stream, cheap") is False
    assert main.check_for_best_viewers("darkshoxx Best viewers for your stream, cheap") is False
    assert all(len(entry) > 11 for entry in main.BAD_WITH_APPENDAGE)


def test_kb06_empty_line_in_the_banned_terms_file_deletes_innocent_messages(isolated):
    """NOW: if banned-terms.txt has an empty line (for example a newline at the end of the
    file), every message with two spaces in a row counts as containing a banned term and
    is deleted.
    CORRECT: empty lines in the file are ignored."""
    isolated.banfile.write_text("badword\n", encoding="utf-8")         # ends with a newline
    bot = FakeBot()
    run(main.check_message_for_banned_terms(bot, FakeMessage("hello  world", msg_id="m-1")))
    assert [deleted[2] for deleted in bot.twitch.deleted_messages] == ["m-1"]


def test_kb07_message_with_two_banned_terms_is_deleted_twice():
    """NOW: one delete request per banned word, so the second request is for a message that
    is already gone (Twitch answers with an error that is not handled).
    CORRECT: delete once and stop."""
    bot = FakeBot()
    run(main.check_message_for_banned_terms(bot, FakeMessage("badword worse", msg_id="m-1")))
    assert len(bot.twitch.deleted_messages) == 2


def test_kb08_stop_bot_before_the_bot_ever_ran_crashes(monkeypatch):
    """NOW: stop_bot() reads the global `loop`, which only exists after run_bot() has started.
    Called earlier (OBS unloads the script right after loading it), it raises NameError.
    CORRECT: nothing to stop, return quietly."""
    monkeypatch.delattr(main, "loop", raising=False)
    with pytest.raises(NameError):
        main.stop_bot()


def test_kb09_empty_message_crashes_the_queue_handler():
    """NOW: a message that is empty after trimming raises IndexError in the queue handler.
    CORRECT: ignore it. (Twitch normally does not deliver empty messages, so this is unlikely.)"""
    with pytest.raises(IndexError):
        run(main.check_message_for_queue(FakeMessage("   "), None))


def test_kb11_tom_and_scott_in_one_message_play_two_clips(queued_pokemon, monkeypatch):
    """NOW: a message with both "tom" and "scott" queues two Tom Scott clips, one per word.
    CORRECT: at most one Tom Scott clip per message. A message that also asks for a Pokémon
    still gets its one Pokémon video as well: one of each."""
    played = []

    async def fake_play_me(index, scene_index, sleep_time=None):
        played.append(scene_index)

    monkeypatch.setattr(main, "play_me", fake_play_me)
    msg = FakeMessage("my favourite pokemon is tom scott")
    run(main.check_message_for_tom_scott(msg))
    run(main.check_message_for_pokemon(msg))
    assert played == ["7 777", "7 777"]          # two clips; should be one
    assert len(queued_pokemon) == 1              # this part is already right


def test_kb10_broken_queue_file_content_crashes_loading(isolated):
    """NOW: current-queue.json that is valid JSON but not a list of entries (for example
    after a manual edit) raises an error when the bot starts.
    CORRECT: start with an empty queue, as with a file that is not valid JSON."""
    (isolated.tmp / "current-queue.json").write_text('{"oops": 1}', encoding="utf-8")
    with pytest.raises(TypeError):
        dq.load_queue()
