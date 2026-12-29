"""Reads a share of a total or an average (D155): "berapa persen transport bulan ini",
"rata2 pengeluaran per hari bulan ini".

A share is one total (a name or a category) divided by the side's whole total over the same
period. An average is one total divided by the days, weeks or whole months of its period.
Both need a period the person named: "rata2 bensin per minggu" has no span to divide, so the
AI answers. Their words (words/*/share.txt, average.txt, per_*.txt) are changers to every
other reader; here they are taken out, and what is left must read as a plain total.
"""

from collections.abc import Sequence
from dataclasses import replace
from datetime import date, timedelta
from typing import Final

from ava.ask.plain_periods import Period
from ava.ask.plain_tokens import Token, pieces_of
from ava.ask.recipes.reading import Per, Reading, RecipeAsked
from ava.ask.recipes.reading_compare import total_of
from ava.ask.recipes.reading_words import recipe_lexicon

SHARE_WORDS: Final = frozenset({"share", "share_of"})
PER_OF_WORD: Final[dict[str, Per]] = {"per_day": "day", "per_week": "week", "per_month": "month"}
DAYS_IN_WEEK: Final = 7
# An average needs at least two of its unit in the period: an average over one day, one
# week or one month is the total itself, so such a question is left to the AI.
FEWEST_UNITS: Final = 2


def _ratio_values(pieces: Sequence[Token]) -> list[str]:
    return [str(piece.value) for piece in pieces if piece.role == "changer" and piece.value]


def _is_ratio_word(piece: Token) -> bool:
    return piece.role == "changer" and (
        piece.value in SHARE_WORDS or piece.value == "average" or piece.value in PER_OF_WORD
    )


def _share(pieces: Sequence[Token], asked: RecipeAsked) -> Reading | None:
    """A named total's share of the side's whole: there must be a name or a category. Its
    "dari" and a "total" word only say what the part is taken from."""
    kept = [piece for piece in pieces if not _is_ratio_word(piece) and piece.role != "total"]
    reading = total_of(kept, asked)
    if reading is None or not (reading.names or reading.category):
        return None
    return replace(reading, asking="share")


def _average(pieces: Sequence[Token], per: Per, asked: RecipeAsked) -> Reading | None:
    kept = [piece for piece in pieces if not _is_ratio_word(piece)]
    reading = total_of(kept, asked)
    return None if reading is None else replace(reading, asking="average", per=per)


def _whole_months(period: Period) -> int:
    return (period.last.year - period.first.year) * 12 + period.last.month - period.first.month + 1


def units_of(reading: Reading) -> int:
    """What an average divides by: the period's days (for a day or a week) or its months."""
    assert reading.period is not None  # read_ratio needs a named period
    if reading.per == "month":
        return _whole_months(reading.period)
    return (reading.period.last - reading.period.first).days + 1


def _is_divisible(reading: Reading, today: date) -> bool:
    """Whether an average's period holds two or more of its unit, and, per month, only
    months that have wholly passed (a running month isn't a month's worth)."""
    if reading.per is None:
        return True  # a share
    assert reading.period is not None  # the caller checks
    period = reading.period
    if reading.per == "month":
        is_month_end = (period.last + timedelta(days=1)).day == 1
        if period.first.day != 1 or not is_month_end or period.last >= today:
            return False
    least = FEWEST_UNITS * DAYS_IN_WEEK if reading.per == "week" else FEWEST_UNITS
    return units_of(reading) >= least


def _named(reading: Reading | None, today: date) -> tuple[Reading, ...]:
    if reading is None or reading.period is None or reading.is_period_assumed:
        return ()
    return (reading,) if _is_divisible(reading, today) else ()


def read_ratio(question: str, asked: RecipeAsked) -> tuple[Reading, ...]:
    """The share's or the average's one reading, or none."""
    pieces = tuple(pieces_of(question, recipe_lexicon(asked.own_categories)))
    values = _ratio_values(pieces)
    shares, averages = values.count("share"), values.count("average")
    pers: list[Per] = [PER_OF_WORD[value] for value in values if value in PER_OF_WORD]
    if shares == 1 and averages == 0 and not pers and values.count("share_of") <= 1:
        return _named(_share(pieces, asked), asked.today)
    if averages == 1 and shares == 0 and len(pers) == 1 and "share_of" not in values:
        return _named(_average(pieces, pers[0], asked), asked.today)
    return ()
