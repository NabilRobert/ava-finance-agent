"""The words of a holdings question code answers itself (D155), in Indonesian and English.

Closed tables, as D125's are (ask/plain_words.py): a question is read only when every word
in it is one of these, one of the holding words below, or a filler. Japanese is off
(D154), so it has none: a Japanese question goes to the model as before. Each table leaves
out the words with a second meaning, so they send the question on:
- "cicilan", "kredit", "kpr" and "paylater": a monthly payment as often as what is owed;
- "dana" (the DANA wallet, or a fund), "lm", "deposit", "yen", "bond": too short or too
  often something else (an expense, a film);
- "kekayaan" alone: owned or net, either;
- time words ("bulan lalu", "end of October"): a past day is the agent's, with its tool.
"""

from typing import Final

from ava.metadata.vocabulary import HoldingKind
from ava.parsing.holding_words import CURRENCY_WORDS, HOLDING_KINDS

HOW_MUCH: Final = (
    "berapa", "brp", "brapa", "berapakah", "seberapa", "how much", "what is", "what's",
    "whats", "what are", "how much is", "how much are",
)  # fmt: skip
HOLDINGS_WORDS: Final = ("aset", "asset", "assets", "holdings", "holding", "harta")
LIST_WORDS: Final = (
    "list", "list each one", "each one", "each", "every", "sebutkan", "daftar", "semua",
    "masing-masing", "all",
)  # fmt: skip
TOTAL_WORDS: Final = ("total", "jumlah", "seluruh", "in total", "altogether")
OWED_WORDS: Final = (
    "utang", "hutang", "debt", "debts", "owe", "owed", "pinjaman", "loan", "loans",
)  # fmt: skip
NET_WORTH_WORDS: Final = (
    "net worth", "kekayaan bersih", "harta bersih", "nilai bersih", "aset bersih",
)  # fmt: skip
BIGGEST_WORDS: Final = (
    "terbesar", "biggest", "largest", "worth the most", "the most", "most valuable",
    "paling besar", "paling berharga", "paling mahal", "tertinggi",
)  # fmt: skip
FILLERS: Final = (
    # Indonesian
    "saya", "aku", "gue", "gw", "ku", "punya", "yang", "ada", "sekarang", "saat ini", "nilai",
    "nilainya", "dan", "dengan", "ya", "dong", "sih", "nih", "tolong", "apa", "mana",
    "yang mana", "kah",
    # English
    "my", "i", "is", "are", "the", "of", "now", "right now", "currently", "worth", "value",
    "do i", "do i have", "have", "and", "with", "their", "them", "which", "one", "please", "in",
    "tell me", "show me",
)  # fmt: skip


def _is_spelled(word: str) -> bool:
    """A currency's word, not its mark: "$" and "€" are no words to read ("us$" neither)."""
    return word.replace(" ", "").isalpha()


# Holding words beyond the repo's kinds (parsing/holding_words.py): stocks, with no kind of
# their own (D61), are matched by a kind the person named, such as "Saham", so None.
EXTRA_HOLDING_WORDS: Final[tuple[tuple[HoldingKind | None, tuple[str, ...]], ...]] = (
    (HoldingKind.CASH, ("cash", "tunai")),
    (HoldingKind.PROPERTY, ("property", "properti")),
    (None, ("saham", "stock", "stocks", "shares")),
    (
        HoldingKind.FOREIGN_CURRENCY,
        tuple(word for words in CURRENCY_WORDS.values() for word in words if _is_spelled(word)),
    ),
)
UNSURE_HOLDING_WORDS: Final = frozenset({"dana", "lm", "deposit"})


def holding_words() -> dict[str, HoldingKind | None]:
    """Each Latin holding word code reads, and its kind. What is owed has its own words."""
    found: dict[str, HoldingKind | None] = {}
    for kind, _side, words in HOLDING_KINDS:
        if kind == HoldingKind.LOAN:
            continue
        found.update({word: kind for word in words if word.isascii()})
    for kind, words in EXTRA_HOLDING_WORDS:
        found.update({word: kind for word in words})
    return {word: kind for word, kind in found.items() if word not in UNSURE_HOLDING_WORDS}
