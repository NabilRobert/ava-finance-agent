"""Whether stress comes with a money question (bug 233): "kopi bulan ini naik ga, aku stres"
asks for figures, and figures win over the kind line (D156). Read by ask/kind_line.py for
stress only; wanting to die or to hurt oneself always gets the line. Stress that names money
itself ("aku stres, uangku abis di mana aja", bug 235) goes to a reader or the model too: the
model has the same kind line. Debt is no money here: "aku stres banget sama utang" keeps it.

A period, a category or a holding alone asks nothing ("tiap bulan aku nangis", "aku stres
banget sama utang"): an asking, comparing, listing or how-much word from the recipe
lexicon must come with one.
"""

import re
from itertools import chain
from typing import Final

from ava.ask.holdings_reader import HOLDINGS_LEXICON
from ava.ask.phrase_matching import compile_phrase
from ava.ask.plain_tokens import Role, Token, normalized, pieces_of
from ava.ask.recipes.reading_words import (
    COMPARE_BETWEEN,
    COMPARE_LINK,
    COMPARE_RISE,
    COMPARE_RISE_END,
    COMPARE_RISE_VERB,
    COMPARE_SPENDING,
    COMPARING,
    RECIPE_LEXICON,
    SPENT_MORE,
    WHERE_WENT,
    WHY,
)
from ava.ask.role_words import spaced
from ava.metadata.vocabulary import HoldingKind
from ava.parsing.holding_words import BALANCE_WORDS, HOLDING_KINDS
from ava.parsing.keywords import INCOME_CATEGORIES

ASKING_ROLES: Final[frozenset[Role]] = frozenset(
    {"how_much", "list", "total", "asks_last", "asks_when", "asks_count"}
)
# compare_tail ("ga") and compare_from ("from") compare nothing alone, so they aren't here.
ASKING_CHANGERS: Final = frozenset(
    {
        COMPARING,
        COMPARE_RISE,
        COMPARE_RISE_END,
        COMPARE_RISE_VERB,
        COMPARE_LINK,
        COMPARE_BETWEEN,
        COMPARE_SPENDING,
        WHY,
        WHERE_WENT,
        SPENT_MORE,
    }
)
SUBJECT_ROLES: Final[frozenset[Role]] = frozenset(
    {"period", "month", "year", "category", "category_word", "measure", "maybe_measure", "money"}
)
PERIOD_ROLES: Final[frozenset[Role]] = frozenset({"period", "month", "year"})
# Asking words that can ask about the feeling itself: "kenapa", "dibanding bulan lalu".
FEELING_CHANGERS: Final = frozenset({WHY, COMPARING, COMPARE_LINK, COMPARE_BETWEEN})
# Money itself, by the lexicons' own roles: "uang", "pengeluaran", "gaji" (an income category).
MONEY_ROLES: Final[frozenset[Role]] = frozenset({"money", "measure", "maybe_measure"})
# Money held, by the holdings parser's own kinds and balance words: "tabungan", "saldo".
MONEY_KINDS: Final = frozenset({HoldingKind.SAVINGS, HoldingKind.CASH, HoldingKind.E_WALLET})


def _money_held_patterns() -> list[re.Pattern[str]]:
    held = (kind_words for kind, _, kind_words in HOLDING_KINDS if kind in MONEY_KINDS)
    words = (*chain.from_iterable(held), *BALANCE_WORDS)
    return [compile_phrase(spaced(normalized(word))) for word in words]


MONEY_HELD: Final = _money_held_patterns()
HOLDING_ROLES: Final[frozenset[Role]] = frozenset({"holding", "holdings_word", "owed", "net_worth"})


def _asks(piece: Token) -> bool:
    return piece.role in ASKING_ROLES or (
        piece.role == "changer" and piece.value in ASKING_CHANGERS
    )


def _may_ask_about_the_feeling(piece: Token) -> bool:
    return piece.role == "asks_when" or piece.value in FEELING_CHANGERS


def asks_about_figures(text: str) -> bool:
    """Whether `text` asks, compares, lists or asks how much about a period, a category, a
    measure or a holding. A period alone counts only beside a word that asks about figures:
    "kenapa hari ini aku stres banget" asks about the feeling."""
    pieces = pieces_of(text, RECIPE_LEXICON)
    asking = [piece for piece in pieces if _asks(piece)]
    if not asking:
        return False
    subjects = {piece.role for piece in pieces if piece.role in SUBJECT_ROLES}
    if subjects - PERIOD_ROLES:
        return True
    if any(piece.role in HOLDING_ROLES for piece in pieces_of(text, HOLDINGS_LEXICON)):
        return True
    return bool(subjects) and not all(_may_ask_about_the_feeling(piece) for piece in asking)


def names_money(text: str) -> bool:
    """Whether `text` names money itself: money, spending or income, a salary, or money held."""
    for piece in pieces_of(text, RECIPE_LEXICON):
        if piece.role in MONEY_ROLES or (
            piece.role == "category" and piece.value in INCOME_CATEGORIES
        ):
            return True
    plain = normalized(text)
    return any(pattern.search(plain) for pattern in MONEY_HELD)
