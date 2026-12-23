"""main.py: spotting spam bots, the ban countdown, and deleting messages with banned terms."""
import pytest

from shoxx_twitch_bot.bot import main
from support import FakeBot, FakeMessage, run

FANCY = "Ｈｅｌｌｏ ｗｏｒｌｄ ｆｒｉｅｎｄｓ"


# ── spam phrases ──────────────────────────────────────────────────────────────
@pytest.mark.critical
@pytest.mark.parametrize("text", [
    "Best viewers on streamboo.com",                 # known start
    "Cheap viewers on my site",                      # known start
    "B e s t  v i e w e r s here",                   # spaces are removed first
    '"Best" \'viewers\' for you',                    # quotes are removed first
    "BEST VIEWERS FOR YOU",                          # case is ignored
    "Bést vïewers for you",                          # accents are removed
    "get them at streamboo.com",                     # known ending
    "visit stream-promotion.ru",
    "@darkshoxx Best viewers for your stream, cheap",    # channel name in front (was known bug KB05)
    "darkshoxx Best viewers for your stream, cheap",
    "@darkshoxx, best viewers for your stream, cheap",
])
def test_spam_phrases_are_detected(text):
    assert main.check_for_best_viewers(text) is True
    assert main.check_for_bot(text) is True


@pytest.mark.critical
@pytest.mark.parametrize("text", [
    "hello everyone",
    "who are the best players of this game?",
    "",
    "spin",
    "I love the viewers here",
    "@darkshoxx hello there",
    "darkshoxx",
])
def test_normal_messages_are_not_spam(text):
    assert main.check_for_best_viewers(text) is False
    assert main.check_for_bot(text) is False


# ── fancy-unicode check ───────────────────────────────────────────────────────
@pytest.mark.critical
def test_fancy_unicode_counts_only_on_a_first_message():
    assert main.check_for_cancer(FakeMessage(FANCY, first=True)) is True
    assert main.check_for_cancer(FakeMessage(FANCY, first=False)) is False
    assert main.check_for_cancer(FakeMessage("hello there everyone", first=True)) is False


def test_owner_test_switch(monkeypatch):
    owner_msg = FakeMessage(FANCY, user="DarkShoxx", first=False)
    assert main.check_for_cancer(owner_msg) is False
    monkeypatch.setattr(main, "CANCER_TEST_AS_OWNER", True)
    assert main.check_for_cancer(owner_msg) is True
    assert main.check_for_cancer(FakeMessage(FANCY, user="someone", first=False)) is False


# ── abort flag ────────────────────────────────────────────────────────────────
def test_abort_flag_set_and_get():
    assert run(main.get_abort()) is False
    run(main.set_abort(True))
    assert run(main.get_abort()) is True


def test_abort_message_sets_the_flag(no_sleep):
    assert run(main.check_message_for_abort(FakeMessage("ABORT"))) is True
    assert main.ABORT is True
    assert no_sleep == [main.BAN_TIMEOUT]


def test_other_message_does_not_abort(no_sleep):
    assert run(main.check_message_for_abort(FakeMessage("abort please"))) is False
    assert main.ABORT is False
    assert no_sleep == []


# ── ban countdown ─────────────────────────────────────────────────────────────
@pytest.mark.critical
def test_countdown_ends_in_a_ban_for_a_first_message(no_sleep):
    msg = FakeMessage("spam", user="spammer", first=True)
    to_ban = run(main.begin_ban_countdown(msg))
    assert to_ban is msg.user
    assert msg.replies[0].startswith("Warning! You (spammer) will be bonked in 5 seconds!")
    assert msg.replies[1:4] == ["3 spammer BOP", "2 spammer BOP", "1 spammer BOP"]
    assert msg.replies[-1] == "YOUR FATE WAS SEALED! BONK BOP"
    assert len(no_sleep) == main.BAN_TIMEOUT + 1      # one second per tick, one at the end


@pytest.mark.critical
def test_countdown_spares_the_user_after_abort(no_sleep):
    main.ABORT = True
    msg = FakeMessage("spam", user="spammer", first=True)
    assert run(main.begin_ban_countdown(msg)) is None
    assert msg.replies[-1] == "Your Life was spared!"


def test_countdown_never_bans_a_returning_chatter(no_sleep):
    msg = FakeMessage("spam", user="regular", first=False)
    assert run(main.begin_ban_countdown(msg)) is None
    assert msg.replies[-1] == "YOUR FATE WAS SEALED! BONK BOP"


# ── the whole violation check ─────────────────────────────────────────────────
@pytest.mark.critical
def test_spam_bot_is_banned_and_announced(isolated, no_sleep):
    bot = FakeBot()
    msg = FakeMessage("Best viewers on streamboo.com", user="spammer", first=True, user_id="u-77")
    assert run(main.check_message_for_violations(bot, msg)) is True
    assert bot.twitch.bans == [("broadcaster-1", "moderator-1", "u-77", "GET REKT")]
    assert {"type": "ban", "user": "spammer"} in isolated.http.events()


@pytest.mark.critical
def test_clean_message_is_no_violation(isolated, no_sleep):
    bot = FakeBot()
    msg = FakeMessage("hello everyone", first=True)
    assert run(main.check_message_for_violations(bot, msg)) is False
    assert bot.twitch.bans == []
    assert msg.replies == []
    assert isolated.http.calls == []


@pytest.mark.critical
def test_aborted_countdown_bans_nobody(isolated, no_sleep):
    main.ABORT = True
    bot = FakeBot()
    msg = FakeMessage("Best viewers on streamboo.com", first=True)
    assert run(main.check_message_for_violations(bot, msg)) is True
    assert bot.twitch.bans == []
    assert isolated.http.events() == []


def test_fancy_unicode_first_message_is_a_violation(no_sleep):
    bot = FakeBot()
    msg = FakeMessage(FANCY, user="fancy", first=True, user_id="u-9")
    assert run(main.check_message_for_violations(bot, msg)) is True
    assert [ban[2] for ban in bot.twitch.bans] == ["u-9"]


# ── banned terms ──────────────────────────────────────────────────────────────
@pytest.mark.critical
def test_message_with_a_banned_term_is_deleted():
    bot = FakeBot()
    run(main.check_message_for_banned_terms(bot, FakeMessage("you are a badword person", msg_id="m-5")))
    assert bot.twitch.deleted_messages == [("broadcaster-1", "moderator-1", "m-5")]


def test_message_without_banned_terms_is_kept():
    bot = FakeBot()
    run(main.check_message_for_banned_terms(bot, FakeMessage("you are a nice person")))
    assert bot.twitch.deleted_messages == []


@pytest.mark.parametrize("text", ["Badword", "BADWORD", "badword!", "(badword)", "a 'Worse.' thing"])
def test_banned_term_ignores_capitals_and_punctuation_around_the_word(text):
    bot = FakeBot()
    run(main.check_message_for_banned_terms(bot, FakeMessage(text, msg_id="m-1")))
    assert [deleted[2] for deleted in bot.twitch.deleted_messages] == ["m-1"]


@pytest.mark.parametrize("text", ["badwords", "notbadword", "bad word", "bad-word"])
def test_banned_term_does_not_match_inside_a_word(text):
    bot = FakeBot()
    run(main.check_message_for_banned_terms(bot, FakeMessage(text)))
    assert bot.twitch.deleted_messages == []


def test_banned_term_with_its_own_punctuation_and_capitals(isolated):
    isolated.banfile.write_text("B@d!\n  spaced  \n", encoding="utf-8")
    bot = FakeBot()
    run(main.check_message_for_banned_terms(bot, FakeMessage("that is b@d!", msg_id="m-1")))
    run(main.check_message_for_banned_terms(bot, FakeMessage("so spaced out", msg_id="m-2")))
    assert [deleted[2] for deleted in bot.twitch.deleted_messages] == ["m-1", "m-2"]


def test_empty_lines_in_the_banned_terms_file_are_ignored(isolated):
    """Was known bug KB06: a line break at the end of the file made "" a banned term, and
    every message with two spaces in a row was deleted."""
    isolated.banfile.write_text("badword\n\n   \n", encoding="utf-8")
    bot = FakeBot()
    run(main.check_message_for_banned_terms(bot, FakeMessage("hello  world ,  ok")))
    assert bot.twitch.deleted_messages == []


def test_message_with_two_banned_terms_is_deleted_once():
    """Was known bug KB07: one delete request per banned word."""
    bot = FakeBot()
    run(main.check_message_for_banned_terms(bot, FakeMessage("badword worse", msg_id="m-1")))
    assert [deleted[2] for deleted in bot.twitch.deleted_messages] == ["m-1"]
