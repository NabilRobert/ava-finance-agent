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
HOLDING_ROLES: Final[frozenset[Role]] = frozenset({"holding", "holdings_word", "owed", "net_worth"})


def _asks(piece: Token) -> bool:
    return piece.role in ASKING_ROLES or (
        piece.role == "changer" and piece.value in ASKING_CHANGERS
    )


def asks_about_figures(text: str) -> bool:
    """Whether `text` asks, compares, lists or asks how much about a period, a category, a
    measure or a holding."""
    pieces = pieces_of(text, RECIPE_LEXICON)
    if not any(_asks(piece) for piece in pieces):
        return False
    if any(piece.role in SUBJECT_ROLES for piece in pieces):
        return True
    return any(piece.role in HOLDING_ROLES for piece in pieces_of(text, HOLDINGS_LEXICON))
