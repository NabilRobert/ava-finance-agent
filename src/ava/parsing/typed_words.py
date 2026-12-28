"""Words people type in place of a button, kept in one place for Ava and every front end.

"batal" ends a bare amount's wait in Ava (entries/name_wait.py) and drops a draft on
WhatsApp (whatsapp/words.py). "bantuan" is help on WhatsApp and Telegram
(bot/handlers.py), and Yosan's small-talk lines point to it (ask/prompts.py). Each word is
understood in Indonesian, English and Japanese, whatever the person's language. The first
word of a language is the one shown to people.

A word must be the whole message, read the way WhatsApp reads it (`normal_word`):
full-width letters folded, case and edge spaces aside, and a final "!" or "." dropped. So
"Batal!" cancels, and "batal beli kopi 20rb" is an entry.

QUESTION_WORDS (parsing/holding_words.py) and REPORT_WORDS open a question or a report
("berapa pengeluaranku", "apa?", "cek saldo"), so that wait answers them as themselves too.
NEVER_A_NAME holds every word WhatsApp reads as a button (whatsapp/words.py), so a bare
amount's wait (entries/name_wait.py) never takes "ya" or "simpan" typed on Telegram or the
web as the amount's name. A test keeps the two in step.
"""

import unicodedata
from typing import Final, Literal

from ava.parsing.holding_words import QUESTION_WORDS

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
# The quick questions under an answer (D125, ask/quick_questions.py), typed alone on
# WhatsApp: this month's spending, what is left, spending by category.
THIS_MONTH_WORDS: Final[dict[WordLanguage, tuple[str, ...]]] = {
    "id": ("bulan ini",),
    "en": ("this month",),
    "ja": ("今月",),
}
LEFT_WORDS: Final[dict[WordLanguage, tuple[str, ...]]] = {
    "id": ("sisa", "sisa bulan ini"),
    "en": ("left", "what's left"),
    "ja": ("残り",),
}
BY_CATEGORY_WORDS: Final[dict[WordLanguage, tuple[str, ...]]] = {
    "id": ("per kategori",),
    "en": ("by category",),
    "ja": ("カテゴリ別",),
}
type QuickKind = Literal["this_month", "left", "by_category"]
QUICK_WORDS: Final[dict[QuickKind, dict[WordLanguage, tuple[str, ...]]]] = {
    "this_month": THIS_MONTH_WORDS,
    "left": LEFT_WORDS,
    "by_category": BY_CATEGORY_WORDS,
}
# The assets word: the total on both chats, or the notice that switches assets on (D119).
ASSETS_WORDS: Final[dict[WordLanguage, tuple[str, ...]]] = {
    "id": ("aset", "/aset"),
    "en": ("assets", "/aset"),
    "ja": ("資産", "/aset"),
}
TRAILING_MARKS: Final = "!.。！"
# A question with no question word, asking for a sum or a report: "total belanja minggu
# ini", "laporan", "sisa uang". Read as the first word, as a question word is, so "isi
# saldo gopay" can still name an amount.
REPORT_WORDS: Final = (
    "total", "jumlah", "rekap", "laporan", "ringkasan", "saldo", "sisa", "pengeluaran",
)  # fmt: skip
# Words that only ask to look, before what to look at: "cek saldo". Alone, "cek" can name.
LOOK_WORDS: Final = ("cek", "check")
OWNED_ENDINGS: Final = ("ku", "mu", "nya")  # "pengeluaranku", "apanya"
QUESTION_MARKS: Final = "?？"  # normal_word keeps them: "apa?" is still "apa" here


def _spellings(words: dict[WordLanguage, tuple[str, ...]]) -> frozenset[str]:
    return frozenset(spelling for spellings in words.values() for spelling in spellings)


# WhatsApp's typed words (whatsapp/words.py: WORDS) as normal_word reads them, slash
# commands and the connect code aside: none of them is ever an amount's name. Kept here,
# not read from WhatsApp's table, as Ava never imports a front end.
NEVER_A_NAME: Final[frozenset[str]] = frozenset(
    {
        "ya", "iya", "y", "simpan", "yes", "save", "はい", "保存",
        "ubah", "ganti", "edit", "change", "変更", "修正",
        "web", "ウェブ", "hubungkan", "connect", "接続", "?",
        "setuju", "agree", "i agree", "同意", "同意する",
        "hapus data", "delete my data", "データ削除", "urungkan", "undo", "元に戻す",
        "ringkasan mati", "summary off", "まとめオフ", "ringkasan nyala", "summary on", "まとめオン",
        "bukan saya", "not me", "私ではない", "自分ではない",
        "lapor", "report", "報告", "nanti", "nanti saja", "later", "あとで", "後で",
        "topik baru", "new topic", "新しい話題",
        "pengaturan", "settings", "設定", "lewati", "skip", "スキップ",
        "aset", "assets", "資産", "aset mati", "assets off", "資産オフ",
        "sheet", "シート", "perbarui sheet", "update sheet", "シート更新",
        "sheet mati", "sheet off", "シートオフ",
        *_spellings(CANCEL_WORDS),
        *_spellings(HELP_WORDS),
        *_spellings(THIS_MONTH_WORDS),
        *_spellings(LEFT_WORDS),
        *_spellings(BY_CATEGORY_WORDS),
    }
)  # fmt: skip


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


def is_assets_word(text: str) -> bool:
    return _is_one_of(text, ASSETS_WORDS)


def is_never_a_name(text: str) -> bool:
    return normal_word(text) in NEVER_A_NAME or quick_word_of(text) is not None


def quick_word_of(text: str) -> QuickKind | None:
    """The quick question a message is only the word of, typed with a final ? or ？ or not
    ("Bulan ini?"); None for anything else. A question mark asks it, so it is no other word
    (bug hunt 161)."""
    asked = normal_word(text).rstrip(QUESTION_MARKS).strip()
    for kind, spellings in QUICK_WORDS.items():
        if asked in _spellings(spellings):
            return kind
    return None


def opens_a_question(text: str) -> bool:
    """The message's first word (after a look word) is a question or report word, maybe
    with an -ku, -mu or -nya ending: "berapa pengeluaranku", "apa?", "cek saldo"."""
    words = normal_word(text).rstrip(QUESTION_MARKS).split()
    if len(words) > 1 and words[0] in LOOK_WORDS:
        words = words[1:]
    if not words:
        return False
    opening_words = (*QUESTION_WORDS, *REPORT_WORDS)
    return any(words[0].removesuffix(ending) in opening_words for ending in ("", *OWNED_ENDINGS))
