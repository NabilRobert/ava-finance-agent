"""How a category or asset kind a person makes is named (D60, D61), shared by Yosan and the
bot: each word capitalised, the rest lower case, single spaces, so "kopi  SUSU" and "Kopi
Susu" are one.

A name is also read as it looks. NFKC turns full-width letters into plain ones, and what
nobody sees (a zero-width space) is dropped, as clean_text drops it from a message
(src/ava/parsing/amount.py). Otherwise "Tabungan" with a hidden character would get past
the fixed names, sit beside its twin, or never be found in a message.

One invisible character is kept: a zero-width joiner between two emoji, as it glues
👨‍👩‍👧 into one family and 🏳️‍🌈 into one flag. Between letters it is hidden, and dropped.
"""

import unicodedata
from typing import Final

# Format marks, control characters and lone surrogates: the categories clean_text drops.
INVISIBLE_CATEGORIES: Final = ("Cf", "Cc", "Cs")
ZERO_WIDTH_JOINER: Final = "\u200d"
# An emoji is a symbol (So); a skin tone (Sk) or the emoji-style mark U+FE0F (Mn) can end
# the one before a joiner.
EMOJI_ENDS: Final = ("So", "Sk", "Mn")


def _joins_two_emoji(text: str, place: int) -> bool:
    if text[place] != ZERO_WIDTH_JOINER or place == 0 or place == len(text) - 1:
        return False
    before = unicodedata.category(text[place - 1])
    return before in EMOJI_ENDS and unicodedata.category(text[place + 1]) == "So"


def _is_seen(text: str, place: int) -> bool:
    character = text[place]
    if character.isspace() or _joins_two_emoji(text, place):
        return True
    return unicodedata.category(character) not in INVISIBLE_CATEGORIES


def tidy_name(typed: str) -> str:
    """ "kopi  SUSU" -> "Kopi Susu"."""
    normal = unicodedata.normalize("NFKC", typed)
    seen = "".join(normal[place] for place in range(len(normal)) if _is_seen(normal, place))
    return " ".join(word[:1].upper() + word[1:].lower() for word in seen.split())
