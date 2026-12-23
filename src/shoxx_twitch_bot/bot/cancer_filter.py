"""
cancer_filter.py

Detects "fancy unicode" spam (𝐁𝐨𝐥𝐝, ｆｕｌｌｗｉｄｔｈ, ᴄᴀɴᴀᴅɪᴀɴ ᑭᖇᴏᗰᴏ ...) using decancer.

A character counts as "cancer" when BOTH are true:
  1. its Unicode name marks it as a stylised lookalike of a Latin letter / digit
     (see _STYLISED_PREFIXES), and
  2. decancer actually cures it into plain ASCII.

Condition 1 keeps legitimate chat safe: decancer also "cures" Cyrillic, Greek,
Japanese, emoji, accented Latin etc. into ASCII, so using decancer alone would
flag normal non-English chatters (a Russian sentence scores 97%).

Requires: pip install decancer-py
"""

import unicodedata
from functools import lru_cache

import decancer_py

CANCER_RATIO = 0.80      # message must be MORE than this fraction cancer characters
CANCER_MIN_CHARS = 8     # ...and have at least this many counted characters (avoids flagging "Ｈｉ")

# Unicode name prefixes of stylised lookalike letters. Add to this tuple if a new font slips through.
_STYLISED_PREFIXES = (
    "MATHEMATICAL",                              # 𝐁𝐨𝐥𝐝 𝐼𝑡𝑎𝑙𝑖𝑐 𝓢𝓬𝓻𝓲𝓹𝓽 𝕯𝖔𝖚𝖇𝖑𝖊 𝚖𝚘𝚗𝚘
    "DOUBLE-STRUCK", "SCRIPT", "BLACK-LETTER",   # ℍ ℓ ℬ ℨ
    "FULLWIDTH",                                 # Ｈｅｌｌｏ
    "SUPERSCRIPT", "SUBSCRIPT", "LATIN SUBSCRIPT",
    "MODIFIER LETTER SMALL", "MODIFIER LETTER CAPITAL",
    "CANADIAN SYLLABICS",                        # ᐯ ᗯ ᖇ ᗰ ᑎ ᑭ ᕼ ᗩ
    "CHEROKEE",                                  # Ꭺ Ᏼ Ꮯ
    "TAG LATIN",
)
# Enclosed forms (ⓑ 🅑 🄑 🅱 🇧): only when they enclose a Latin letter or digit, so enclosed CJK is left alone.
_ENCLOSED_PREFIXES = (
    "CIRCLED", "NEGATIVE CIRCLED", "PARENTHESIZED", "SQUARED", "NEGATIVE SQUARED",
    "DINGBAT NEGATIVE CIRCLED", "REGIONAL INDICATOR",
)


def _is_ignorable(ch: str) -> bool:
    """Combining marks and invisible format characters are excluded from the count entirely."""
    cat = unicodedata.category(ch)
    return cat.startswith("M") or cat == "Cf"


@lru_cache(maxsize=8192)
def _is_cancer_char(ch: str) -> bool:
    if ch.isascii():
        return False
    name = unicodedata.name(ch, "")
    stylised = (
        name.startswith(_STYLISED_PREFIXES)
        or "SMALL CAPITAL" in name               # ᴀ ʙ ᴄ ᴅ ᴇ
        or (name.startswith(_ENCLOSED_PREFIXES)
            and ("LATIN" in name or "DIGIT" in name or name.startswith("REGIONAL INDICATOR")))
    )
    if not stylised:
        return False
    cured = str(decancer_py.parse(ch))
    return bool(cured) and cured.isascii() and cured != ch


def cancer_ratio(text: str) -> tuple[float, int]:
    """Return (fraction of counted characters that are cancer, number of counted characters).
    Whitespace, combining marks and invisible characters are not counted."""
    chars = [c for c in text if not c.isspace() and not _is_ignorable(c)]
    if not chars:
        return 0.0, 0
    return sum(_is_cancer_char(c) for c in chars) / len(chars), len(chars)


def is_cancer_message(text: str) -> bool:
    ratio, count = cancer_ratio(text)
    return count >= CANCER_MIN_CHARS and ratio > CANCER_RATIO
