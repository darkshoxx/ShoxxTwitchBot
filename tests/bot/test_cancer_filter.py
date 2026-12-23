"""cancer_filter.py: spotting "fancy unicode" spam without flagging normal chatters."""
import pytest

from shoxx_twitch_bot.bot import cancer_filter
from shoxx_twitch_bot.bot import main

FULLWIDTH = "Ｈｅｌｌｏ ｗｏｒｌｄ ｆｒｉｅｎｄｓ"
RUSSIAN = "Привет всем, как у вас дела сегодня"
JAPANESE = "こんにちは皆さん、お元気ですか"


def test_plain_ascii_has_ratio_zero():
    ratio, count = cancer_filter.cancer_ratio("hello world")
    assert ratio == 0.0
    assert count == 10          # the space is not counted


def test_empty_and_whitespace_only_text():
    assert cancer_filter.cancer_ratio("") == (0.0, 0)
    assert cancer_filter.cancer_ratio("   \n\t") == (0.0, 0)
    assert cancer_filter.is_cancer_message("") is False


@pytest.mark.critical
def test_fullwidth_spam_is_flagged():
    ratio, count = cancer_filter.cancer_ratio(FULLWIDTH)
    assert ratio == 1.0
    assert count == 17
    assert cancer_filter.is_cancer_message(FULLWIDTH) is True


@pytest.mark.critical
def test_the_real_spam_sample_is_flagged():
    assert cancer_filter.is_cancer_message(main.BAD_CANDIDATE) is True


@pytest.mark.critical
@pytest.mark.parametrize("text", [
    RUSSIAN,
    JAPANESE,
    "Ça va très bien, merci beaucoup à tous",
    "great stream today 🎉🎉🎉🎉🎉🎉🎉🎉🎉",
    "an ordinary english sentence",
])
def test_normal_chat_is_not_flagged(text):
    assert cancer_filter.is_cancer_message(text) is False


def test_short_fancy_text_is_not_flagged():
    # fewer than CANCER_MIN_CHARS counted characters
    ratio, count = cancer_filter.cancer_ratio("Ｈｉ")
    assert (ratio, count) == (1.0, 2)
    assert cancer_filter.is_cancer_message("Ｈｉ") is False


def test_ratio_must_be_above_the_threshold():
    # 8 fancy + 2 plain = exactly 0.80, which is not MORE than 0.80
    text = "ＡＢＣＤＥＦＧＨab"
    ratio, count = cancer_filter.cancer_ratio(text)
    assert count == 10
    assert ratio == pytest.approx(0.8)
    assert cancer_filter.is_cancer_message(text) is False
    # 9 fancy + 1 plain = 0.90
    assert cancer_filter.is_cancer_message("ＡＢＣＤＥＦＧＨＩa") is True


def test_combining_marks_and_invisible_characters_are_not_counted():
    # 'e' + combining accent, then a zero-width joiner
    ratio, count = cancer_filter.cancer_ratio("e\u0301\u200d")
    assert count == 1
    assert ratio == 0.0


@pytest.mark.parametrize("char, expected", [
    ("a", False),            # ASCII
    ("é", False),            # accented Latin
    ("я", False),            # Cyrillic
    ("Ａ", True),            # fullwidth
    ("𝐁", True),            # mathematical bold
    ("ᴀ", True),            # small capital
    ("ⓑ", True),            # circled Latin letter
    ("㊊", False),           # circled CJK: enclosed, but not a Latin letter
])
def test_single_characters(char, expected):
    assert cancer_filter._is_cancer_char(char) is expected


def test_ignorable_characters():
    assert cancer_filter._is_ignorable("\u0301") is True     # combining mark
    assert cancer_filter._is_ignorable("\u200d") is True     # zero-width joiner
    assert cancer_filter._is_ignorable("a") is False
