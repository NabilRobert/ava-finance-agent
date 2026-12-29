"""A follow-up to a question code read (D155): the last recipe with one part changed.

"kalau bulan lalu?" after "berapa kopi bulan ini" is the coffee total last month. Nothing new
is stored: answer.py rebuilds the last recipe from the previous question the app already
remembers, read as code read it then. A follow-up may change:
- the period ("bulan lalu", "selama ini");
- the name or category ("kalo bensin?");
- the side ("kalo pemasukan?");
- what is asked ("yang paling besar?", "terakhir kapan?", "berapa kali?");
- how many ("kalo 5?").
Every word of it must be one of those, after an opener ("kalau", "and", "what about"). Any
other word, a part asked twice, or nothing changed: no reading, and the AI answers.
"""

from collections.abc import Sequence
from typing import Final

from ava.ask.plain_periods import Period
from ava.ask.plain_reader import period_of_tokens
from ava.ask.plain_tokens import Role, normalized, pieces_of
from ava.ask.plain_words import INCOME_CATEGORIES
from ava.ask.recipes.reading import (
    ASKING_BY_ROLE,
    SIDE_BY_MEASURE,
    Asking,
    Parts,
    Reading,
    RecipeAsked,
    count_of,
    is_readable,
    kind_of,
    parts_of,
)
from ava.ask.recipes.reading_names import names_of
from ava.ask.recipes.reading_words import FOLLOW_UP_OPENERS, recipe_lexicon
from ava.ask.recipes.unnamed_periods import period_when_none_named
from ava.metadata.vocabulary import EntryDirection

# The only roles a follow-up's words may have: each changes one part of the last recipe.
FOLLOW_UP_ROLES: Final[frozenset[Role]] = frozenset(
    {
        "filler", "break", "period", "month", "year", "every_date", "category", "unknown",
        "joiner", "asks_last", "asks_when", "asks_count", "list", "how_much", "total",
        "measure", "maybe_measure", "count",
    }
)  # fmt: skip
TOTALS: Final[frozenset[Asking]] = frozenset({"total", "count"})
# The roles that say what is asked or when: a follow-up with none of them names only a name.
ASKING_OR_WHEN: Final[frozenset[Role]] = frozenset(
    {"asks_last", "asks_when", "asks_count", "list", "how_much", "total", "every_date"}
)


def _without_opener(question: str) -> str:
    """The follow-up after "kalau", "and", "what about" (the longest opener first)."""
    text = " ".join(normalized(question).split())
    for opener in FOLLOW_UP_OPENERS:
        if text == opener or text.startswith(f"{opener} "):
            return text[len(opener) :].strip()
    return text


def _asking(parts: Parts, previous: Reading) -> Asking | None:
    """What is asked now: the kind named, else the last one; None for two kinds at once."""
    named: list[Asking] = [a for role, a in ASKING_BY_ROLE.items() if parts.roles[role]]
    if "biggest" in parts.measures:
        named.append("biggest")
    if parts.roles["asks_when"] and named != ["last"]:
        return None
    if len(named) > 1:
        return None
    if named:
        return named[0]
    asks_total = parts.roles["total"] or parts.roles["how_much"]
    return "total" if asks_total and previous.asking not in TOTALS else previous.asking


def _side(parts: Parts, asked: RecipeAsked, previous: Reading) -> EntryDirection | None:
    """The side named, or a category's own side; else the last one's."""
    if parts.measures - {*SIDE_BY_MEASURE, "biggest"}:
        return None  # a measure no recipe does ("sisa")
    sides = {SIDE_BY_MEASURE[m] for m in parts.measures if m in SIDE_BY_MEASURE}
    if len(sides) > 1:
        return None
    if not parts.categories:
        return sides.pop() if sides else previous.side
    income = INCOME_CATEGORIES | frozenset(asked.own_income_categories)
    is_income_category = parts.categories[0] in income
    if is_income_category and sides == {EntryDirection.SPENDING}:
        return None
    if is_income_category:
        return EntryDirection.INCOME
    return sides.pop() if sides else EntryDirection.SPENDING


def _period(
    parts: Parts, asking: Asking, asked: RecipeAsked, previous: Reading
) -> tuple[Period | None, bool] | None:
    """The period named, every date, or the last one's. The last time looks at every date;
    a total after a last time names no period of its own, so it is this month, said."""
    if parts.roles["every_date"]:
        return None if parts.periods else (None, False)
    if parts.periods:
        period = period_of_tokens(parts.periods, asked.today)
        return None if period is None else (period, False)
    if asking == "last":
        return None, False
    if previous.asking == "last":
        assumed = period_when_none_named(kind_of(asking, parts), asked.today)
        return None if assumed is None else (assumed, True)
    return previous.period, previous.is_period_assumed


def _names_only_a_name(parts: Parts) -> bool:
    """ "bensin?": a name and nothing else, which could as well be a new message."""
    says_more = parts.periods or parts.categories or parts.measures or parts.counts
    return (
        bool(parts.names.names)
        and not says_more
        and not any(parts.roles[r] for r in ASKING_OR_WHEN)
    )


def _follow_up(
    parts: Parts, asked: RecipeAsked, previous: Reading, has_opener: bool
) -> Reading | None:
    asking = _asking(parts, previous)
    if asking is None or len(parts.categories) > 1:
        return None
    if _names_only_a_name(parts) and not has_opener:
        return None  # "oke makasih" is no name change; "kalo bensin?" is
    count = count_of(parts, asking) if parts.counts or asking != previous.asking else previous.count
    side = _side(parts, asked, previous)
    period = _period(parts, asking, asked, previous)
    if count is None or side is None or period is None:
        return None
    names, category = previous.names, previous.category
    has_subject = bool(parts.names.names or parts.categories)
    if side != previous.side and not has_subject and (names or category):
        return None  # "kalo pemasukan?" after coffee: income in all, or coffee's? Unclear.
    if has_subject:
        names = parts.names.names
        category = parts.categories[0] if parts.categories else None
    when, is_assumed = period
    reading = Reading(asking, side, when, is_assumed, names, category, count)
    return None if reading == previous else reading


def follow_up_readings(
    question: str, asked: RecipeAsked, previous: Sequence[Reading]
) -> tuple[Reading, ...]:
    """Each of the last question's readings with the follow-up's change; none if the
    follow-up has a word that changes no part, or the likeliest reading can't take it."""
    text = _without_opener(question)
    has_opener = text != " ".join(normalized(question).split())
    pieces = tuple(pieces_of(text, recipe_lexicon(asked.own_categories)))
    names = names_of(pieces)
    if not previous or names is None or any(p.role not in FOLLOW_UP_ROLES for p in pieces):
        return ()
    parts = parts_of(pieces, names)
    if not is_readable(parts, pieces, asked) or parts.is_spending_or_belanja:
        return ()
    readings = [_follow_up(parts, asked, reading, has_opener) for reading in previous]
    if readings[0] is None:
        return ()
    return tuple(dict.fromkeys(reading for reading in readings if reading is not None))
