"""Whether stress comes with a money question (bug 233): "kopi bulan ini naik ga, aku stres"
asks for figures, and figures win over the kind line (D156). Read by ask/kind_line.py for
stress only; wanting to die or to hurt oneself always gets the line.

A period, a category or a holding alone asks nothing ("tiap bulan aku nangis", "aku stres
banget sama utang"): an asking, comparing, listing or how-much word from the recipe
lexicon must come with one.
"""

from typing import Final

from ava.ask.holdings_reader import HOLDINGS_LEXICON
from ava.ask.plain_tokens import Role, Token, pieces_of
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
