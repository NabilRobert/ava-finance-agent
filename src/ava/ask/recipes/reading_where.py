"""Reads "kenapa aku boros?", "habis ke mana?" and "lebih boros ga?" (D155), by word roles.

These ask where this month's money went. Code answers with figures only (where_went.py):
this month up to today against the same days last month, and the categories that rose most.
It never says why, and never calls anyone boros.

A question is read when it holds a where-went phrase ("habis ke mana", words/*/
where_went.txt), or "where" with a money word and one that it went ("where is my money
going"), or a word that spending rose ("boros", "lebih boros", "spending so much",
"gede banget"; "naik" only beside "kenapa" or a spending word; "cepet" only beside money
running out), with "kenapa", "di mana" or a yes/no tail around it. "Padahal baru tanggal
12" may say today's day; any other day leaves it to the AI.
Every other word must be one that says nothing more: a filler, "uang", "pengeluaran", or
"bulan ini". A name, a category, another period or any other changer ("kenapa kopi naik",
"habis ke mana bulan lalu", "tanpa kopi") leaves it to the AI. After an earlier turn, only a
where-went phrase or "kenapa" is read: "lebih boros ga?" there may ask about the last subject.

"Bulan lalu" is read only as the base of a word that compares spending ("lebih boros dari
bulan lalu", "spending more than last month"), with "dari"/"dr" right before it, or of a
comparing word in a question that says spending rose or asks why ("am i overspending
compared to last month"): that is the base the answer compares with anyway (bug 215).
"Boros bulan lalu" still asks about last month.
"""

from collections.abc import Sequence
from typing import Final

from ava.ask.plain_tokens import Role, Token, pieces_of
from ava.ask.recipes.reading import RecipeAsked
from ava.ask.recipes.reading_words import (
    COMPARE_RISE,
    COMPARE_RISE_END,
    COMPARE_RISE_VERB,
    COMPARE_SPENDING,
    COMPARE_TAIL,
    COMPARING,
    DAY_SAID,
    FAST,
    GONE,
    SPENT_HIGH,
    SPENT_MORE,
    WHERE_AT,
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
# Words that compare, which say spending rose only beside "kenapa" or a spending word.
COMPARES: Final = frozenset({COMPARING, COMPARE_RISE, COMPARE_RISE_END, COMPARE_RISE_VERB})
# Changers the question may hold, each read as the docstring says.
READ_CHANGERS: Final = frozenset(
    {WHY, WHERE_WENT, COMPARE_TAIL, WHERE_AT, FAST, GONE, SPENT_HIGH, *ROSE, *COMPARES}
)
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
    return _value(piece) in READ_CHANGERS


def _may_name_a_base(pieces: Sequence[Token]) -> bool:
    """Whether "bulan lalu" may stand as the base: after a word that compares spending, as
    reading_compare.py reads it, or after a comparing word ("dibanding", "compared to") when
    the question says spending rose or asks why. Before one ("bulan lalu lebih boros ga?") it
    is what is asked about, and so it is after a bare rise: "kenapa naik bulan lalu" asks why
    last month rose (bug 221)."""
    values = {_value(piece) for piece in pieces}
    bases = {COMPARE_SPENDING}
    if values & {SPENT_MORE, WHY}:
        bases.add(COMPARING)
    has_comparison = False
    for piece in pieces:
        if _value(piece) in bases:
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
        is_after_rise = at > 0 and _value(pieces[at - 1]) in {
            *ROSE,
            *COMPARES,
            SPENT_HIGH,
            WHERE_AT,
        }
        if not (is_last or is_after_rise):
            return False
    return True


def _without_today_said(pieces: Sequence[Token], asked: RecipeAsked) -> list[Token] | None:
    """The pieces less "padahal baru tanggal 12" when 12 is today; None for any other day
    ("baru tanggal 5" on the 12th may be about something else)."""
    kept: list[Token] = []
    for at, piece in enumerate(pieces):
        if _value(piece) != DAY_SAID:
            if not (at > 0 and _value(pieces[at - 1]) == DAY_SAID):
                kept.append(piece)
            continue
        day = pieces[at + 1] if at + 1 < len(pieces) else None
        if day is None or day.role != "count" or day.value != asked.today.day:
            return None
    return kept


def _pieces(question: str, asked: RecipeAsked) -> list[Token] | None:
    pieces = pieces_of(question, recipe_lexicon(asked.own_categories))
    without_base_leads = _without_leads_into_the_base(pieces)
    if without_base_leads is None:
        return None
    return _without_today_said(without_base_leads, asked)


def _rose(pieces: Sequence[Token], values: set[str | None]) -> bool:
    """Whether the question says spending rose: a rise word, a comparing word beside "kenapa"
    or a spending word, "gede banget" beside a spending or money word, or "cepet" beside
    money running out."""
    has_spending_word = any(_is_spending_word(piece) for piece in pieces)
    has_money = any(piece.role == "money" for piece in pieces)
    if values & ROSE or (values & COMPARES and (WHY in values or has_spending_word)):
        return True
    if SPENT_HIGH in values and (has_spending_word or has_money):
        return True
    return FAST in values and (GONE in values or has_spending_word)


def is_where_went(question: str, asked: RecipeAsked) -> bool:
    """Whether the question asks where this month's money went, as the docstring says."""
    pieces = _pieces(question, asked)
    if pieces is None or not _has_tail_in_place(pieces):
        return False
    has_base = _may_name_a_base(pieces)
    if not all(_is_said_once(piece, has_base) for piece in pieces):
        return False
    values = {_value(piece) for piece in pieces}
    has_money = any(piece.role == "money" for piece in pieces)
    is_going = WHERE_AT in values and GONE in values and has_money
    has_where, has_why = WHERE_WENT in values or is_going, WHY in values
    if asked.has_earlier_turns and not (has_where or has_why):
        return False
    return has_where or _rose(pieces, values)
