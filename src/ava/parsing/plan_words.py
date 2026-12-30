"""What people type in a chat about their plan (D134): "PAKET 48213", the bare digits, and
"paket" alone. Read by code for both chats, never by a model.

A code never ends in 0 (payments/decisions.py), and prices nearly always do. So "paket 15000"
is a parcel to record and "paket 48213" is a code, without asking anyone. A spending that does
look like a code ("paket 12981") still goes in as "beli paket 12981", which the reply says.
"""

import re
from typing import Final

from ava.parsing.typed_words import QUESTION_MARKS, WordLanguage, normal_word

CODE_DIGITS: Final = 5
# The first word of a language is the one shown to people.
PLAN_WORDS: Final[dict[WordLanguage, tuple[str, ...]]] = {
    "id": ("paket",),
    "en": ("plan", "my plan"),
    "ja": ("プラン",),
}
# What WhatsApp tells people to send to pay (D148). The renew topic reads it, with every other
# way to say it (plan_question_words/<language>/renew.txt).
RENEW_WORDS: Final[dict[WordLanguage, str]] = {"id": "perpanjang", "en": "renew", "ja": "更新"}
CODE_MESSAGE: Final = "PAKET {code}"  # what the page and the chats give people to send
SPELLINGS: Final = frozenset(word for words in PLAN_WORDS.values() for word in words)
# The digits may be spaced ("paket 482 13"), as people type a code they read aloud.
WITH_CODE: Final = re.compile(rf"(?:paket|plan|プラン)\s*((?:[0-9]\s*){{{CODE_DIGITS}}})")
BARE_CODE: Final = re.compile(rf"[1-9][0-9]{{{CODE_DIGITS - 2}}}[1-9]")


def read_plan_code(text: str) -> str | None:
    """The code in a message that is only the plan word and a code; None for anything else,
    a price included."""
    found = WITH_CODE.fullmatch(normal_word(text))
    if found is None:
        return None
    return read_bare_code("".join(found.group(1).split()))


def read_bare_code(text: str) -> str | None:
    """Digits alone that could be a code. They are far more often an amount, so the caller
    checks them against the person's own code before taking them as one."""
    normal = normal_word(text)
    return normal if BARE_CODE.fullmatch(normal) else None


def may_hold_a_code(text: str) -> bool:
    return read_plan_code(text) is not None or read_bare_code(text) is not None


def is_plan_word(text: str) -> bool:
    """ "paket" alone, with or without a question mark."""
    return normal_word(text).rstrip(QUESTION_MARKS).strip() in SPELLINGS
