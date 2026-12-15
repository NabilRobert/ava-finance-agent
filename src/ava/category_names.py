"""How a category or asset kind a person makes is named (D60, D61), shared by Yosan and the
bot: each word capitalised, the rest lower case, single spaces, so "kopi  SUSU" and "Kopi
Susu" are one.

A name is also read as it looks. NFKC turns full-width letters into plain ones, and what
nobody sees (a zero-width space) is dropped, as clean_text drops it from a message
(src/ava/parsing/amount.py). Otherwise "Tabungan" with a hidden character would get past
the fixed names, sit beside its twin, or never be found in a message.
"""

import unicodedata
from typing import Final

# Format marks, control characters and lone surrogates: the categories clean_text drops.
INVISIBLE_CATEGORIES: Final = ("Cf", "Cc", "Cs")


def _is_seen(character: str) -> bool:
    return character.isspace() or unicodedata.category(character) not in INVISIBLE_CATEGORIES


def tidy_name(typed: str) -> str:
    """ "kopi  SUSU" -> "Kopi Susu"."""
    seen = "".join(filter(_is_seen, unicodedata.normalize("NFKC", typed)))
    return " ".join(word[:1].upper() + word[1:].lower() for word in seen.split())
