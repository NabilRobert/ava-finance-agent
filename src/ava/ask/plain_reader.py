"""Reads a plain money question (D125), or says it isn't one: pure code, no database.

`read_plain` gives a PlainQuestion only when every word is known (ask/plain_tokens.py) and
the words fit one of the shapes below; otherwise None, and the agent answers as before.

- spending or income, with one period: "berapa pengeluaran bulan ini";
- what is left, with one period or none (this month): "sisa bulan ini";
- one category, with one period: "makan minggu lalu", "how much on food in november";
- every category, with one period: "pengeluaran per kategori bulan ini";
- the biggest N (5 if no number), of one category or all, with one period.

Two periods ("bulan ini dan bulan lalu"), two categories, a count with anything but the
biggest, or a measure that doesn't fit ("sisa makan") is no answer. So is "left" beside
spending or income ("sisa bayar": still to pay), a money word with nothing to measure
("berapa uangku": what is owned), and a side that isn't the category's ("habis gajian":
after payday) (bug 156).
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Literal

from ava.ask.plain_periods import Period, period_of_month, period_of_word, period_of_year
from ava.ask.plain_tokens import Token, lexicon_with, tokens_of
from ava.ask.plain_words import (
    DEFAULT_COUNT,
    DEFAULT_PLURAL_COUNT,
    INCOME_CATEGORIES,
    MAX_COUNT,
    MEASURES,
    PERIOD_WORDS,
    Measure,
    PeriodWord,
)
from ava.ask.rolling_periods import names_rolling_period
from ava.metadata.vocabulary import EntryDirection

type Shape = Literal["total", "left", "category", "categories", "biggest"]
SIDES: frozenset[Measure] = frozenset({"spending", "income"})
LEFT_ONLY: frozenset[Measure] = frozenset({"left"})
BIGGEST_ONLY: frozenset[Measure] = frozenset({"biggest"})
EVERY_CATEGORY_WORDS: frozenset[Measure] = frozenset({"categories", "biggest"})
LISTED_SHAPES: frozenset[str] = frozenset({"total", "category"})  # a list word asks entries
DIRECTION_OF: dict[Measure, EntryDirection] = {
    "spending": EntryDirection.SPENDING,
    "income": EntryDirection.INCOME,
}


@dataclass(frozen=True)
class PlainQuestion:
    shape: Shape
    period: Period
    # Spending or income; None for "left" (both), and for a category named with neither
    # word, whose own entries say which (Gaji is income).
    direction: EntryDirection | None = None
    category: str | None = None  # set for "category", and for "biggest" within one
    count: int = DEFAULT_COUNT  # how many, for "biggest" only


@dataclass(frozen=True)
class _Parts:
    """The tokens sorted by role."""

    measures: frozenset[Measure]
    categories: tuple[str, ...]
    counts: tuple[int, ...]
    period_tokens: tuple[Token, ...]
    says_category: bool
    is_ambiguous: bool
    is_plural: bool
    names_business: bool
    asks_how_much: bool
    names_money: bool
    asks_list: bool  # "daftar", "list", 一覧: the entries themselves
    names_total: bool  # "total", "jumlah", 合計


def _parts_of(tokens: Sequence[Token]) -> _Parts:
    measures: frozenset[Measure] = frozenset(
        _measure(token) for token in tokens if token.role == "measure"
    )
    return _Parts(
        measures=measures,
        categories=tuple(dict.fromkeys(str(t.value) for t in tokens if t.role == "category")),
        counts=tuple(int(t.value) for t in tokens if t.role == "count"),
        period_tokens=tuple(t for t in tokens if t.role in ("period", "month", "year")),
        says_category=any(token.role == "category_word" for token in tokens),
        is_ambiguous=any(token.role == "ambiguous" for token in tokens),
        is_plural=any(token.is_plural for token in tokens),
        names_business=any(token.role == "business" for token in tokens),
        asks_how_much=any(token.role == "how_much" for token in tokens),
        names_money=any(token.role == "money" for token in tokens),
        asks_list=any(token.role == "list" for token in tokens),
        names_total=any(token.role == "total" for token in tokens),
    )


def _measure(token: Token) -> Measure:
    for measure in MEASURES:
        if token.value == measure:
            return measure
    raise ValueError(f"{token.value!r} is not a measure: plain_words.MEASURES has no such key")


def period_of_tokens(tokens: Sequence[Token], today: date) -> Period | None:
    """One period from its tokens: a period word, a month (with or without its year), or a
    year alone. Anything else (two periods, a word with a year) is None."""
    words = [token for token in tokens if token.role == "period"]
    months = [int(token.value) for token in tokens if token.role == "month"]
    years = [int(token.value) for token in tokens if token.role == "year"]
    if len(words) + len(months) > 1 or len(years) > 1 or (words and years):
        return None
    year = years[0] if years else None
    if words:
        return period_of_word(_period_word(words[0]), today)
    if months:
        return period_of_month(months[0], year, today)
    return period_of_year(year, today) if year is not None else None


def _period_word(token: Token) -> PeriodWord:
    for word in PERIOD_WORDS:
        if token.value == word:
            return word
    raise ValueError(f"{token.value!r} is not a period word: plain_words has no such key")


def _direction(measures: frozenset[Measure]) -> EntryDirection | Literal["both"] | None:
    """The side the words name; "both" when they name spending and income; None if neither."""
    named = [DIRECTION_OF[measure] for measure in measures if measure in DIRECTION_OF]
    if len(named) > 1:
        return "both"
    return named[0] if named else None


def _asks_every_category(parts: _Parts, others: frozenset[Measure]) -> bool:
    """ "Per kategori", "categories", or "kategori" with no category named; "the biggest
    category" too. Never with a category named or a count."""
    wants = "categories" in others or (parts.says_category and not parts.categories)
    return wants and others <= EVERY_CATEGORY_WORDS and not parts.categories


def _shape(parts: _Parts) -> Shape | None:
    """Which question the words ask, or None if they don't fit one."""
    others = parts.measures - SIDES
    if parts.counts and others != BIGGEST_ONLY:
        return None
    if others == LEFT_ONLY:
        has_side = bool(parts.measures & SIDES)  # "sisa bayar", "net income": not what is left
        return None if parts.categories or has_side else "left"
    if _asks_every_category(parts, others):
        return "categories"
    if others == BIGGEST_ONLY:
        return "biggest"
    if others:
        return None
    return "category" if parts.categories else "total"


def _question(parts: _Parts, shape: Shape, period: Period) -> PlainQuestion | None:
    """The question read, once its shape and period are known; None if a detail doesn't fit
    (spending and income both, two categories, a count out of bounds)."""
    direction = _direction(parts.measures)
    if direction == "both" or len(parts.categories) > 1 or len(parts.counts) > 1:
        return None
    category = parts.categories[0] if parts.categories else None
    match shape:
        case "total":
            # "how much this month": spending, the usual meaning of a bare "how much".
            spending_unless_income = direction or EntryDirection.SPENDING
            return PlainQuestion(shape, period, spending_unless_income)
        case "left":
            return PlainQuestion(shape, period)
        case "category":
            return PlainQuestion(shape, period, direction, category)
        case "categories":
            return PlainQuestion(shape, period, direction or EntryDirection.SPENDING)
        case "biggest":
            return _biggest(parts, period, direction, category)


def _biggest(
    parts: _Parts, period: Period, direction: EntryDirection | None, category: str | None
) -> PlainQuestion | None:
    """The biggest N: the one with no number ("expenses": 5), at most the entries table's
    10; spending unless income is named."""
    unsaid = DEFAULT_PLURAL_COUNT if parts.is_plural else DEFAULT_COUNT
    count = parts.counts[0] if parts.counts else unsaid
    if not 1 <= count <= MAX_COUNT:
        return None
    spending_unless_income = direction or EntryDirection.SPENDING
    return PlainQuestion("biggest", period, spending_unless_income, category, count)


@dataclass(frozen=True)
class Asked:
    """Who asks, as far as reading goes: their today and own categories, whether earlier
    turns came before (a question with no measure, "how much this month?", then leans on
    them), and whether it's a business's question ("the business's spending")."""

    today: date
    own_categories: Iterable[str] = ()  # spending and income alike
    is_follow_up: bool = False
    is_business: bool = False
    own_income_categories: Iterable[str] = ()  # those of own_categories that are income


def _fits_asker(parts: _Parts, asked: Asked) -> bool:
    if parts.is_ambiguous or (parts.names_business and not asked.is_business):
        return False
    if parts.names_money and not (parts.measures or parts.categories):
        return False  # "berapa uangku bulan ini": what is owned or left, not spent
    has_measure = bool(parts.measures or parts.categories or parts.says_category)
    return has_measure or (parts.asks_how_much and not asked.is_follow_up)


def read_plain(question: str, asked: Asked) -> PlainQuestion | None:
    """The plain question asked; None for the agent."""
    tokens = tokens_of(question, lexicon_with(asked.own_categories))
    # "In the last week" is seven days, not last calendar week: no period reads that.
    if tokens is None or names_rolling_period(question):
        return None
    parts = _parts_of(tokens)
    if not _fits_asker(parts, asked):
        return None
    shape = _shape(parts)
    if shape is None or _wants_every_entry(parts, shape):
        return None
    period = period_of_tokens(parts.period_tokens, asked.today)
    if period is None and shape == "left" and not parts.period_tokens:
        period = period_of_word("this_month", asked.today)
    if period is None:
        return None
    read_as = _question(parts, shape, period)
    if read_as is None or not _sides_agree(read_as, asked):
        return None
    return read_as


def _wants_every_entry(parts: _Parts, shape: Shape) -> bool:
    """ "List my expenses this month": the agent lists them all, where code would show 3.
    Not the biggest N, per category or what is left, nor a question naming a total."""
    return parts.asks_list and shape in LISTED_SHAPES and not parts.names_total


def _sides_agree(question: PlainQuestion, asked: Asked) -> bool:
    """A side named with a category is that category's side: "habis gajian" (after payday)
    and "masuk kategori makan" (falls under Makan) ask something else."""
    if question.category is None or question.direction is None:
        return True
    income = INCOME_CATEGORIES | frozenset(asked.own_income_categories)
    is_income = question.direction == EntryDirection.INCOME
    return is_income == (question.category in income)
