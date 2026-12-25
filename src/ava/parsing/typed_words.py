"""Words people type in place of a button, kept in one place for Ava and every front end.

"batal" ends a bare amount's wait in Ava (entries/name_wait.py) and drops a draft on
WhatsApp (whatsapp/words.py). "bantuan" is help on WhatsApp and Telegram
(bot/handlers.py), and Yosan's small-talk lines point to it (ask/prompts.py). Each word is
understood in Indonesian, English and Japanese, whatever the person's language. The first
word of a language is the one shown to people.

A word must be the whole message, read the way WhatsApp reads it (`normal_word`):
full-width letters folded, case and edge spaces aside, and a final "!" or "." dropped. So
"Batal!" cancels, and "batal beli kopi 20rb" is an entry.
"""

import unicodedata
from typing import Final, Literal

type WordLanguage = Literal["id", "en", "ja"]

CANCEL_WORDS: Final[dict[WordLanguage, tuple[str, ...]]] = {
    "id": ("batal",),
    "en": ("cancel",),
    "ja": ("取消", "キャンセル"),
}
HELP_WORDS: Final[dict[WordLanguage, tuple[str, ...]]] = {
    "id": ("bantuan",),
    "en": ("help",),
    "ja": ("ヘルプ",),
}
TRAILING_MARKS: Final = "!.。！"


def normal_word(text: str) -> str:
    """Full-width letters folded (NFKC), lower case, edge spaces and a final ! or . gone."""
    return unicodedata.normalize("NFKC", text).strip().lower().rstrip(TRAILING_MARKS).strip()


def _is_one_of(text: str, words: dict[WordLanguage, tuple[str, ...]]) -> bool:
    normal = normal_word(text)
    return any(normal in spellings for spellings in words.values())


def is_cancel_word(text: str) -> bool:
    return _is_one_of(text, CANCEL_WORDS)


def is_help_word(text: str) -> bool:
    return _is_one_of(text, HELP_WORDS)
