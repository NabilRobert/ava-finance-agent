"""The typed words that stand in for Telegram's buttons on WhatsApp, in one table (D69).

WAHA's reply buttons don't work, so every button becomes a word: "ya" saves the newest draft,
"ubah" edits it, "batal" drops it (W1). Telegram's commands become words too: "setuju"
accepts the agreement, "hapus data" and "urungkan" are /delete and /undo, and "ringkasan
mati" and "ringkasan nyala" are /summary off and on (D89), and "bukan saya" is a password
notice's "Not me" button (D92), "lapor" is /lapor (D98), and "nanti" is the first setup's
"Later" (D43), and "topik baru" is /new. "pengaturan" asks the setup's questions again and
"lewati" keeps an answer as it is (D113); Telegram has no such command, it uses the web.
Telegram's commands are spellings too ("/web", "/help"), so habits from Telegram work, and
any other "/..." is read as help, never sent to Ask, as Telegram never sends one to the
model (bug hunt 113). Each word is understood in Indonesian, English and Japanese whatever
the person's language, since people mix them; Yosan shows the first word of their own
language. "bulan ini", "sisa" and "per kategori" ask Telegram's quick questions (D125).
A word must be the whole message, case and spacing aside, so "ya ampun mahal" is an entry,
not a yes. The edit fillers ("jadi", "change it to") are the one exception: they are dropped
from the edge of an edit, never read as a message on their own.
"""

import re
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from ava.parsing.typed_words import (
    ASSETS_WORDS,
    BY_CATEGORY_WORDS,
    CANCEL_WORDS,
    HELP_WORDS,
    LEFT_WORDS,
    QUESTION_MARKS,
    THIS_MONTH_WORDS,
    normal_word,
)
from ava.whatsapp.connect import CONNECT_WORD
from bot.language import Language


class Word(StrEnum):
    YES = "yes"  # save the newest draft, or confirm a connect code
    EDIT = "edit"  # write the newest draft again
    CANCEL = "cancel"  # drop the newest draft
    WEB = "web"  # the sign-in link for the web app (D30)
    HELP = "help"
    CONNECT = "connect"  # followed by the 6-digit code (W3)
    AGREE = "agree"  # accept the agreement shown (D89); "ya" does too, right after it
    DELETE = "delete"  # ask to delete everything, as /delete
    UNDO = "undo"  # keep everything after all, within the 3 days, as /undo
    SUMMARY_OFF = "summary_off"  # as /summary off
    SUMMARY_ON = "summary_on"  # as /summary on
    NOT_ME = "not_me"  # the answer to a password notice: "Not me" (D92)
    REPORT = "report"  # report a problem or suggest an idea, as /lapor (D98)
    LATER = "later"  # the first setup's way out, as Telegram's "Later": defaults for the rest
    NEW_TOPIC = "new_topic"  # Ask answers without the earlier questions, as /new (D37)
    ASSETS = "assets"  # the total, or the notice that switches assets on, as /aset (D119)
    ASSETS_OFF = "assets_off"  # switch assets off, keeping the holdings
    SHEET = "sheet"  # the Google Sheet: its state, or the web page that connects it (D120)
    SHEET_UPDATE = "sheet_update"  # update it now, or try a lost or paused one again
    SHEET_OFF = "sheet_off"  # disconnect it, asked once
    SETTINGS = "settings"  # change the language, currency or time zone later (D113)
    SKIP = "skip"  # in the settings: keep this one as it is
    # The quick questions Telegram shows as buttons under an answer (D125).
    THIS_MONTH = "this_month"  # this month's spending
    LEFT = "left"  # what is left this month
    BY_CATEGORY = "by_category"  # this month's spending by category


# Per word, per language: the word shown first, then other spellings people type.
WORDS: Final[dict[Word, dict[Language, tuple[str, ...]]]] = {
    Word.YES: {"id": ("ya", "iya", "y", "simpan"), "en": ("yes", "save"), "ja": ("はい", "保存")},
    Word.EDIT: {"id": ("ubah", "ganti"), "en": ("edit", "change"), "ja": ("変更", "修正")},
    Word.CANCEL: CANCEL_WORDS,  # shared with Ava's bare-amount wait (D112)
    Word.WEB: {"id": ("web", "/web"), "en": ("web", "/web"), "ja": ("ウェブ", "web", "/web")},
    # The help word is shared with Telegram and the small-talk lines (D112); "/start" from
    # someone already in: a newcomer's is answered by the guide before words.
    Word.HELP: {
        language: (*spellings, "/help", "/start", "?") for language, spellings in HELP_WORDS.items()
    },
    # Yosan fills this word in for the person (Ava's connect message), so it comes from there.
    Word.CONNECT: {"id": (CONNECT_WORD.lower(),), "en": ("connect",), "ja": ("接続",)},
    Word.AGREE: {"id": ("setuju",), "en": ("agree", "i agree"), "ja": ("同意", "同意する")},
    # Two words, so an entry or a question that mentions deleting never asks to delete. The
    # agreement names /delete and /undo (v7), so Telegram's commands work here too (bug 79).
    Word.DELETE: {
        "id": ("hapus data", "/delete"),
        "en": ("delete my data", "/delete"),
        "ja": ("データ削除", "/delete"),
    },
    Word.UNDO: {"id": ("urungkan", "/undo"), "en": ("undo", "/undo"), "ja": ("元に戻す", "/undo")},
    Word.SUMMARY_OFF: {
        "id": ("ringkasan mati", "/summary off"),
        "en": ("summary off", "/summary off"),
        "ja": ("まとめオフ", "/summary off"),
    },
    Word.SUMMARY_ON: {
        "id": ("ringkasan nyala", "/summary on"),
        "en": ("summary on", "/summary on"),
        "ja": ("まとめオン", "/summary on"),
    },
    Word.NOT_ME: {"id": ("bukan saya",), "en": ("not me",), "ja": ("私ではない", "自分ではない")},
    Word.REPORT: {"id": ("lapor", "/lapor"), "en": ("report", "/lapor"), "ja": ("報告", "/lapor")},
    Word.LATER: {"id": ("nanti", "nanti saja"), "en": ("later",), "ja": ("あとで", "後で")},
    Word.NEW_TOPIC: {
        "id": ("topik baru", "/new"),
        "en": ("new topic", "/new"),
        "ja": ("新しい話題", "/new"),
    },
    Word.SETTINGS: {
        "id": ("pengaturan", "/settings"),
        "en": ("settings", "/settings"),
        "ja": ("設定", "/settings"),
    },
    Word.SKIP: {"id": ("lewati",), "en": ("skip",), "ja": ("スキップ",)},
    Word.ASSETS: ASSETS_WORDS,  # shared with Telegram, which reads "aset" alone as /aset
    Word.ASSETS_OFF: {"id": ("aset mati",), "en": ("assets off",), "ja": ("資産オフ",)},
    Word.SHEET: {"id": ("sheet", "/sheet"), "en": ("sheet", "/sheet"), "ja": ("シート", "/sheet")},
    Word.SHEET_UPDATE: {
        "id": ("perbarui sheet",),
        "en": ("update sheet",),
        "ja": ("シート更新",),
    },
    Word.SHEET_OFF: {"id": ("sheet mati",), "en": ("sheet off",), "ja": ("シートオフ",)},
    # Shared with Ava's bare-amount wait, which never takes them as a name (D125).
    Word.THIS_MONTH: THIS_MONTH_WORDS,
    Word.LEFT: LEFT_WORDS,
    Word.BY_CATEGORY: BY_CATEGORY_WORDS,
}
SHEET_WORDS: Final = frozenset({Word.SHEET, Word.SHEET_UPDATE, Word.SHEET_OFF})
# The quick questions are questions, so they are still themselves with a "?" ("Bulan ini?",
# bug 160). No other word is: "?" alone is help, and "simpan?" asks rather than saves.
QUICK_QUESTION_WORDS: Final = frozenset({Word.THIS_MONTH, Word.LEFT, Word.BY_CATEGORY})
# Any message starting with "/" is a command: one no word names is read as help, so "/foo",
# "/summary" alone, "/" or "/ new" never reach Ask (bug hunts 113, 115). Telegram's group
# form names the bot after an "@" ("/new@yosan_bot"); that name is dropped before reading.
COMMAND_START: Final = "/"
BOT_NAME_AFTER_COMMAND: Final = re.compile(r"^(/[^\W\d_]\w*)@\w+")
# Words that only say "change it to" around an edit after "ubah" (D109). They are dropped
# before the edit is read, so "jadi 25rb" changes the amount rather than renaming the draft
# "jadi". Not Words: a Word is a whole message, while these sit at the edge of one, so "ubah"
# alone stays the Word that opens an edit. "ganti" alone is left out, since "ganti oli 150rb"
# (an oil change) is a name; "ganti jadi" is never one. Japanese puts the verb last, so its
# filler ends the edit: "30000円に変更".
EDIT_FILLERS_BEFORE: Final[dict[Language, tuple[str, ...]]] = {
    "id": ("ubah jadi", "ganti jadi", "ubah", "jadi"),
    "en": ("change it to", "change to", "make it", "change"),
    "ja": ("変更",),
}
EDIT_FILLERS_AFTER: Final[dict[Language, tuple[str, ...]]] = {
    "id": (),
    "en": (),
    "ja": ("に変更", "へ変更"),
}
FALLBACK_LANGUAGE: Final[Language] = "id"  # the connect message Yosan fills in is Indonesian
# Numbered choices (amounts, setup answers) go up to 9, so a bare number up to 9 is a choice,
# never an amount: "5" off a list of three gets the list again, while "35000" is an entry.
LARGEST_CHOICE_NUMBER: Final = 9
# The answers that mean no to a yes-or-no question, beside "batal".
NO_WORDS: Final = frozenset(
    {"bukan", "tidak", "nggak", "gak", "enggak", "no", "nope", "いいえ", "違います"}
)


@dataclass(frozen=True)
class Typed:
    """A message read as a word: which one, in which language it was typed, and a code."""

    word: Word
    language: Language  # FALLBACK_LANGUAGE when the spelling names none (see names_language)
    # None: no code. Only CONNECT carries one: the digits typed after the word, any number of
    # them, so a code a digit short is still a connect attempt (bug 132); claim checks length.
    code: str | None = None
    # False for a spelling every language shares ("/help", "?"): it says nothing about which
    # language the person speaks, so a stranger's language comes from elsewhere.
    names_language: bool = True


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
    normal = normal_word(text)
    head, _, rest = normal.partition(" ")
    found = _find(head)
    if found is not None and found[0] is Word.CONNECT:
        code = rest.replace(" ", "")
        is_digits = code.isascii() and code.isdecimal()
        return Typed(Word.CONNECT, found[1], code) if is_digits else None
    found = _find(normal) or _quick_question(normal)
    if found is not None:
        return Typed(*found, names_language=not _is_shared(found[0], normal))
    if normal.startswith(COMMAND_START):
        return _command(normal)
    return None


def read_open_word(text: str | None, is_assets_open: bool) -> Typed | None:
    """`read_word`, but while assets are closed (BOT_ASSETS_OPEN) the sheet's words are no
    words: "sheet" is read as any message, and only Telegram's "/sheet" is answered."""
    typed = read_word(text)
    if typed is None or is_assets_open or typed.word not in SHEET_WORDS:
        return typed
    return typed if normal_word(text or "").startswith(COMMAND_START) else None


def _quick_question(normal: str) -> tuple[Word, Language] | None:
    """A quick question's word with its final question marks; None for anything else."""
    found = _find(normal.rstrip(QUESTION_MARKS).strip())
    if found is None or found[0] not in QUICK_QUESTION_WORDS:
        return None
    return found


def _command(normal: str) -> Typed:
    """A message starting with "/": the word its command names, read as Telegram reads it
    (what follows a known command is ignored: "/new please" is /new), else help."""
    command = BOT_NAME_AFTER_COMMAND.sub(r"\1", normal)
    for spelling in (command, command.partition(" ")[0]):
        found = _find(spelling)
        if found is not None:
            return Typed(*found, names_language=not _is_shared(found[0], spelling))
    return Typed(Word.HELP, FALLBACK_LANGUAGE, names_language=False)


def _is_shared(word: Word, spelling: str) -> bool:
    """Whether every language spells the word this way, as Telegram's commands are."""
    return all(spelling in spellings for spellings in WORDS[word].values())


def _longest_first(table: dict[Language, tuple[str, ...]]) -> list[str]:
    """Every language's fillers, longest first, so "ubah jadi" goes whole before "ubah"."""
    fillers = [filler for spellings in table.values() for filler in spellings]
    return sorted(fillers, key=len, reverse=True)


def without_edit_filler(spaced: str) -> str:
    """`spaced` (single-spaced) without a filler before or after the edit, in any language
    and any case; as it was when the filler is all there is."""
    for filler in _longest_first(EDIT_FILLERS_BEFORE):
        head, rest = spaced[: len(filler)], spaced[len(filler) :]
        if head.casefold() == filler and rest.startswith(" "):
            spaced = rest.strip()
            break
    for filler in _longest_first(EDIT_FILLERS_AFTER):
        if spaced.endswith(filler) and len(spaced) > len(filler):
            return spaced[: -len(filler)].strip()
    return spaced


def is_no(text: str, typed: Typed | None) -> bool:
    """Whether a message, read as `typed`, says no to a yes-or-no question."""
    return (typed is not None and typed.word is Word.CANCEL) or normal_word(text) in NO_WORDS


def shown(word: Word, language: Language) -> str:
    """The word as Yosan writes it to a person in this language."""
    return WORDS[word][language][0]
