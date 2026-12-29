"""Reads "kenapa aku boros?", "habis ke mana?" and "lebih boros ga?" (D155), by word roles.

These ask where this month's money went. Code answers with figures only (where_went.py):
this month up to today against the same days last month, and the categories that rose most.
It never says why, and never calls anyone boros.

A question is read when it holds a where-went phrase ("habis ke mana", words/*/
where_went.txt), or a word that spending rose ("boros", "lebih boros", "spending so much";
"naik" only beside "kenapa" or a spending word), with "kenapa" or a yes/no tail around it.
Every other word must be one that says nothing more: a filler, "uang", "pengeluaran", or
"bulan ini". A name, a category, another period or any other changer ("kenapa kopi naik",
"habis ke mana bulan lalu", "tanpa kopi") leaves it to the AI. After an earlier turn, only a
where-went phrase or "kenapa" is read: "lebih boros ga?" there may ask about the last subject.

"Bulan lalu" is read only as the base of a word that compares spending ("lebih boros dari
bulan lalu", "spending more than last month"), with "dari"/"dr" right before it: that is the
base the answer compares with anyway (bug 215). "Boros bulan lalu" still asks about last month.
"""

from collections.abc import Sequence
from typing import Final

from ava.ask.plain_tokens import Role, Token, pieces_of
from ava.ask.recipes.reading import RecipeAsked
from ava.ask.recipes.reading_words import (
    COMPARE_SPENDING,
    COMPARE_TAIL,
    COMPARING,
    SPENT_MORE,
    WHERE_WENT,
    WHY,
    recipe_lexicon,
)

# Pieces that say nothing more about what is asked.
SILENT_ROLES: Final[frozenset[Role]] = frozenset({"filler", "break", "money"})
# What may follow a tail at the question's end: "boros ga sih".
AFTER_A_TAIL: Final[frozenset[Role]] = frozenset({"filler", "break"})
# Words that say spending rose, alone.
ROSE: Final = frozenset({SPENT_MORE, COMPARE_SPENDING})
# The base a word that compares spending may name, and the word that may lead into it ("dari",
# "dr": the share reader's, words/id/share_of.txt).
BASE_PERIOD: Final = "last_month"
INTO_THE_BASE: Final = "share_of"


def _value(piece: Token) -> str | None:
    """A changer's value, None for any other piece."""
    return str(piece.value) if piece.role == "changer" else None


def _is_spending_word(piece: Token) -> bool:
    return piece.role in ("measure", "maybe_measure") and piece.value == "spending"


def _is_base(piece: Token) -> bool:
    return piece.role == "period" and piece.value == BASE_PERIOD


def _is_said_once(piece: Token, has_base: bool) -> bool:
    """A piece the question may hold: what it asks, or a word that says nothing more."""
    if piece.role in SILENT_ROLES or _is_spending_word(piece):
        return True
    if piece.role == "period":
        return piece.value == "this_month" or (has_base and _is_base(piece))
    return _value(piece) in {WHY, WHERE_WENT, COMPARING, COMPARE_TAIL, *ROSE}


def _may_name_a_base(pieces: Sequence[Token]) -> bool:
    """Whether "bulan lalu" may stand as the base: after a word that compares spending, as
    reading_compare.py reads it. Before one ("bulan lalu lebih boros ga?") it is what is
    asked about."""
    has_comparison = False
    for piece in pieces:
        if _value(piece) == COMPARE_SPENDING:
            has_comparison = True
        elif _is_base(piece) and not has_comparison:
            return False
    return has_comparison


def _without_leads_into_the_base(pieces: Sequence[Token]) -> list[Token] | None:
    """The pieces less each "dari"/"dr" that sits right before the base; None if one sits
    anywhere else ("berapa persen dari" asks a share)."""
    kept: list[Token] = []
    for at, piece in enumerate(pieces):
        if _value(piece) != INTO_THE_BASE:
            kept.append(piece)
        elif not (at + 1 < len(pieces) and _is_base(pieces[at + 1])):
            return None
    return kept


def _has_tail_in_place(pieces: Sequence[Token]) -> bool:
    """Every tail sits right after a word that spending rose, or at the end."""
    for at, piece in enumerate(pieces):
        if _value(piece) != COMPARE_TAIL:
            continue
        is_last = all(rest.role in AFTER_A_TAIL for rest in pieces[at + 1 :])
        is_after_rise = at > 0 and _value(pieces[at - 1]) in {*ROSE, COMPARING}
        if not (is_last or is_after_rise):
            return False
    return True


def is_where_went(question: str, asked: RecipeAsked) -> bool:
    """Whether the question asks where this month's money went, as the docstring says."""
    pieces = _without_leads_into_the_base(pieces_of(question, recipe_lexicon(asked.own_categories)))
    if pieces is None or not _has_tail_in_place(pieces):
        return False
    has_base = _may_name_a_base(pieces)
    if not all(_is_said_once(piece, has_base) for piece in pieces):
        return False
    values = {_value(piece) for piece in pieces}
    has_where, has_why = WHERE_WENT in values, WHY in values
    has_spending_word = any(_is_spending_word(piece) for piece in pieces)
    rose = bool(values & ROSE) or (COMPARING in values and (has_why or has_spending_word))
    if asked.has_earlier_turns and not (has_where or has_why):
        return False
    return has_where or rose
