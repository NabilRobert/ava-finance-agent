"""Readies a comparison's pieces for recipes/reading_compare.py (D155), by word roles.

People compare in more ways than "X bulan ini vs bulan lalu": a yes/no tail ("naik ga"),
"dari" or "from" after the comparing word, "lebih dari" or "more than" before the period,
"antara ... dan ...", and comparing words that mean spending ("lebih boros", "spend more")
with no subject named. Each of those words is a changer to every other reader (so the AI
answers there); here it is read only in its one place, and anywhere else it stays a changer,
which no total reads. What comes out has one comparing mark where the person compared.
"""

from collections.abc import Sequence
from typing import Final

from ava.ask.plain_tokens import Role, Token
from ava.ask.recipes.reading import PERIOD_ROLES
from ava.ask.recipes.reading_words import (
    COMPARE_BETWEEN,
    COMPARE_FROM,
    COMPARE_LINK,
    COMPARE_RISE,
    COMPARE_SPENDING,
    COMPARE_TAIL,
    COMPARING,
)

MARK: Final = Token("changer", COMPARING)
SPENDING: Final = Token("measure", "spending")
# What may follow a tail at the question's end: "naik ga sih", "naik ga brp".
AFTER_A_TAIL: Final[frozenset[Role]] = frozenset({"filler", "how_much", "break"})


def _is(piece: Token, value: str) -> bool:
    return piece.role == "changer" and piece.value == value


def is_mark(piece: Token) -> bool:
    return _is(piece, COMPARING) or _is(piece, COMPARE_RISE) or _is(piece, COMPARE_SPENDING)


def is_only_rising(pieces: Sequence[Token]) -> bool:
    """Whether the question compares only with words that an amount rose ("kopi bulan ini
    naik ga"), with no word naming what it is compared with ("dari", "vs", "than")."""
    linking = {COMPARING, COMPARE_SPENDING, COMPARE_FROM, COMPARE_LINK, COMPARE_BETWEEN}
    has_rise = False
    for piece in pieces:
        if piece.role == "changer" and (piece.value in linking or piece.value == "share_of"):
            return False
        has_rise = has_rise or _is(piece, COMPARE_RISE)
    return has_rise


def _without_tails(pieces: Sequence[Token]) -> list[Token]:
    """A tail right after a comparing word, or with only fillers after it, left out."""
    kept: list[Token] = []
    for at, piece in enumerate(pieces):
        is_last = all(rest.role in AFTER_A_TAIL for rest in pieces[at + 1 :])
        if _is(piece, COMPARE_TAIL) and (is_last or (kept and is_mark(kept[-1]))):
            continue
        kept.append(piece)
    return kept


def _linked(pieces: Sequence[Token]) -> list[Token]:
    """A "dari" or "from" after a comparing word joins it; a link right before a period
    compares, and "antara" there is left out when the question compares."""
    has_mark = any(is_mark(piece) for piece in pieces)
    kept: list[Token] = []
    for at, piece in enumerate(pieces):
        is_before_period = at + 1 < len(pieces) and pieces[at + 1].role in PERIOD_ROLES
        after_mark = bool(kept) and is_mark(kept[-1])
        joins = _is(piece, "share_of") or _is(piece, COMPARE_FROM) or _is(piece, COMPARE_LINK)
        if joins and after_mark:
            continue
        if _is(piece, COMPARE_LINK) and is_before_period:
            kept.append(MARK)
            continue
        if _is(piece, COMPARE_BETWEEN) and is_before_period and has_mark:
            continue
        kept.append(piece)
    return kept


def _with_spending(pieces: Sequence[Token]) -> list[Token]:
    """A spending comparing word means spending: the measure is added, so with no subject all
    spending is compared, and beside an income word or category the reader refuses the two."""
    if any(_is(piece, COMPARE_SPENDING) for piece in pieces):
        return [SPENDING, *pieces]
    return list(pieces)


def comparison_pieces(pieces: Sequence[Token]) -> list[Token]:
    """The pieces with tails and links read, and comparing words as one mark."""
    readied = _with_spending(_linked(_without_tails(pieces)))
    return [MARK if is_mark(piece) else piece for piece in readied]
