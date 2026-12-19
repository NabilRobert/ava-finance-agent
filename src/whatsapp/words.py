"""The typed words that stand in for Telegram's buttons on WhatsApp, in one table (D69).

WAHA's reply buttons don't work, so every button becomes a word: "ya" saves the newest draft,
"ubah" edits it, "batal" drops it (W1). Each word is understood in Indonesian, English and
Japanese whatever the person's language, since people mix them; Yosan shows the first word
of their own language. A word must be the whole message, case and spacing aside, so
"ya ampun mahal" is an entry, not a yes.
"""

import re
import unicodedata
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from ava.whatsapp_connect import CONNECT_WORD
from bot.language import Language


class Word(StrEnum):
    YES = "yes"  # save the newest draft, or confirm a connect code
    EDIT = "edit"  # write the newest draft again
    CANCEL = "cancel"  # drop the newest draft
    WEB = "web"  # the sign-in link for the web app (D30)
    HELP = "help"
    CONNECT = "connect"  # followed by the 6-digit code (W3)


# Per word, per language: the word shown first, then other spellings people type.
WORDS: Final[dict[Word, dict[Language, tuple[str, ...]]]] = {
    Word.YES: {"id": ("ya", "iya", "y", "simpan"), "en": ("yes", "save"), "ja": ("はい", "保存")},
    Word.EDIT: {"id": ("ubah", "ganti"), "en": ("edit", "change"), "ja": ("変更", "修正")},
    Word.CANCEL: {"id": ("batal",), "en": ("cancel",), "ja": ("取消", "キャンセル")},
    Word.WEB: {"id": ("web",), "en": ("web",), "ja": ("ウェブ", "web")},
    Word.HELP: {"id": ("bantuan",), "en": ("help",), "ja": ("ヘルプ",)},
    # Yosan fills this word in for the person (Ava's connect message), so it comes from there.
    Word.CONNECT: {"id": (CONNECT_WORD.lower(),), "en": ("connect",), "ja": ("接続",)},
}
CODE_PATTERN: Final = re.compile(r"\d{6}")
FALLBACK_LANGUAGE: Final[Language] = "id"  # the connect message Yosan fills in is Indonesian


@dataclass(frozen=True)
class Typed:
    """A message read as a word: which one, in which language it was typed, and a code."""

    word: Word
    language: Language
    code: str | None = None


def _normal(text: str) -> str:
    """Full-width letters folded (NFKC), lower case, edge spaces and a final ! or . gone."""
    return unicodedata.normalize("NFKC", text).strip().lower().rstrip("!.。！").strip()


def _find(text: str) -> tuple[Word, Language] | None:
    for word, by_language in WORDS.items():
        for language, spellings in by_language.items():
            if text in spellings:
                return word, language
    return None


def read_word(text: str | None) -> Typed | None:
    """The word this message is, or None for anything else (an entry or a question)."""
    if text is None:
        return None
    normal = _normal(text)
    head, _, rest = normal.partition(" ")
    found = _find(head)
    if found is not None and found[0] is Word.CONNECT:
        code = rest.replace(" ", "")
        return Typed(Word.CONNECT, found[1], code) if CODE_PATTERN.fullmatch(code) else None
    found = _find(normal)
    return Typed(*found) if found is not None else None


def shown(word: Word, language: Language) -> str:
    """The word as Yosan writes it to a person in this language."""
    return WORDS[word][language][0]
