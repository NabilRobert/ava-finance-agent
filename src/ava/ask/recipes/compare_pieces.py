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
    COMPARE_RISE_END,
    COMPARE_RISE_VERB,
    COMPARE_SPENDING,
    COMPARE_TAIL,
    COMPARING,
)

MARK: Final = Token("changer", COMPARING)
SPENDING: Final = Token("measure", "spending")
# What may follow a tail at the question's end: "naik ga sih", "naik ga brp".
AFTER_A_TAIL: Final[frozenset[Role]] = frozenset({"filler", "how_much", "break"})
# What "naik" or "turun" may follow: "kopi naik", "pengeluaran naik". Before them it is a verb:
# "naik grab" is riding Grab, "turun mesin" an engine overhaul (bug 218).
SUBJECT_ROLES: Final[frozenset[Role]] = frozenset(
    {"unknown", "category", "category_word", "measure", "maybe_measure", "business"}
)
# What a rise that is also a verb never comes right before: "anak naik grab" is a child riding
# Grab, "biaya naik haji" the cost of the pilgrimage, whatever stands before it (bug 223).
NAME_ROLES: Final[frozenset[Role]] = frozenset({"unknown", "category", "category_word", "business"})
RISES: Final = (COMPARE_RISE, COMPARE_RISE_END, COMPARE_RISE_VERB)


def _is(piece: Token, value: str) -> bool:
    return piece.role == "changer" and piece.value == value


def is_mark(piece: Token) -> bool:
    values = (COMPARING, *RISES, COMPARE_SPENDING)
    return any(_is(piece, value) for value in values)


def _is_at_the_end(pieces: Sequence[Token], at: int) -> bool:
    """Only a tail and fillers after it: "bulan ini naik ga?"."""
    rest = pieces[at + 1 :]
    return all(piece.role in AFTER_A_TAIL or _is(piece, COMPARE_TAIL) for piece in rest)


def _is_before_a_base(pieces: Sequence[Token], at: int) -> bool:
    """Right before a word naming what it is compared with: "up from last month"."""
    linking = (COMPARE_FROM, COMPARE_LINK, COMPARING, "share_of")
    return at + 1 < len(pieces) and any(_is(pieces[at + 1], value) for value in linking)


def _is_before_a_name(pieces: Sequence[Token], at: int) -> bool:
    return at + 1 < len(pieces) and pieces[at + 1].role in NAME_ROLES


def _is_rise_in_place(pieces: Sequence[Token], at: int) -> bool:
    """A rise verb after its subject ("kopi naik ga bulan ini") or at the end ("bulan ini
    naik ga"), never before the subject ("naik grab bulan ini", bug 218) or right before a
    name ("tiket naik bus", bug 223). A comparative stands anywhere: "lebih banyak kopi bulan
    ini dibanding bulan lalu" (bug 224). A one-word rise that is no comparative ("up",
    "rose") only at the end or before "from": "make up bulan ini" is a name (bug 219)."""
    if _is(pieces[at], COMPARE_RISE_END):
        return _is_at_the_end(pieces, at) or _is_before_a_base(pieces, at)
    if not _is(pieces[at], COMPARE_RISE_VERB):
        return True
    if _is_before_a_name(pieces, at):
        return False
    has_subject = any(piece.role in SUBJECT_ROLES for piece in pieces[:at])
    return has_subject or _is_at_the_end(pieces, at)


def _is_rise(piece: Token) -> bool:
    return any(_is(piece, value) for value in RISES)


def has_rise_out_of_place(pieces: Sequence[Token]) -> bool:
    """Whether a rise word sits where it is another verb or part of a name: then the
    question is no comparison at all, and the AI answers."""
    return any(
        _is_rise(piece) and not _is_rise_in_place(pieces, at) for at, piece in enumerate(pieces)
    )


def is_only_rising(pieces: Sequence[Token]) -> bool:
    """Whether the question compares only with words that an amount rose ("kopi bulan ini
    naik ga"), with no word naming what it is compared with ("dari", "vs", "than")."""
    linking = {COMPARING, COMPARE_SPENDING, COMPARE_FROM, COMPARE_LINK, COMPARE_BETWEEN}
    has_rise = False
    for piece in pieces:
        if piece.role == "changer" and (piece.value in linking or piece.value == "share_of"):
            return False
        has_rise = has_rise or _is_rise(piece)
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
