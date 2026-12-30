"""Comparisons of two periods on a generated grid (D155): names, ways of comparing and pairs
of periods, on a mid-month day (so a running month is cut to the same days of the other) and
on a month's end. A word that changes the meaning, periods of two units, or no subject must
leave the comparison to the AI."""

from collections.abc import Iterator
from datetime import date, timedelta
from itertools import product
from typing import Final

import pytest

from ava.ask.plain_periods import Period, period_of_word
from ava.ask.plain_words import PeriodWord
from ava.ask.recipes.checks import checked
from ava.ask.recipes.compared import changes
from ava.ask.recipes.reading import RecipeAsked, read_recipes
from ava.ask.recipes.reading_compare import read_comparison

DAYS: Final = (date(2026, 12, 15), date(2026, 12, 31), date(2026, 3, 30))
SHOWN_FAILURES: Final = 20
NAMES: Final = ("kopi", "grab", "netflix", "bensin")
ID_WAYS: Final = (
    "{name} {a} vs {b}", "{name} {a} dibanding {b}", "{name} {a} dibandingkan {b}",
    "berapa {name} {a} dibanding {b}", "{name} {a} sama {b}", "{name} {a} vs {b} naik brp",
    "{name} {a} lebih banyak dari {b}",
)  # fmt: skip
EN_WAYS: Final = (
    "{name} {a} vs {b}", "{name} {a} compared to {b}", "how much {name} {a} compared with {b}",
    "did i spend more on {name} {a} than {b}",
)  # fmt: skip
ID_PAIRS: Final[dict[tuple[str, str], tuple[PeriodWord, PeriodWord]]] = {
    ("bulan ini", "bulan lalu"): ("this_month", "last_month"),
    ("minggu ini", "minggu lalu"): ("this_week", "last_week"),
    ("hari ini", "kemarin"): ("today", "yesterday"),
    ("bulan lalu", "bulan ini"): ("last_month", "this_month"),
}
EN_PAIRS: Final[dict[tuple[str, str], tuple[PeriodWord, PeriodWord]]] = {
    ("this month", "last month"): ("this_month", "last_month"),
    ("this week", "last week"): ("this_week", "last_week"),
    ("today", "yesterday"): ("today", "yesterday"),
}
TURNED: Final = (
    "{name} {a} vs {b} tanpa susu", "rata-rata {name} {a} vs {b}", "berapa kali {name} {a} vs {b}",
    "{name} terbesar {a} vs {b}", "{a} vs {b}", "kenapa {name} {a} naik dari {b}",
    "{name} {a} vs tahun lalu", "{name} {a} vs {a}", "average {name} {a} vs {b}",
    "{name} {a} vs {b} except starbucks",
    "{a} {name} {b}",  # two periods, nothing comparing them
)  # fmt: skip


def _same_days(first: Period, second: Period, today: date, is_month: bool) -> tuple[Period, Period]:
    """The rule written again from the brief: for months, the earlier period cut to a running
    one's days; weeks and days whole."""
    if not is_month:
        return first, second
    if first.last == today:
        days = (first.last - first.first).days
        return first, Period(second.first, min(second.first + timedelta(days=days), second.last))
    if second.last == today:
        days = (second.last - second.first).days
        return Period(first.first, min(first.first + timedelta(days=days), first.last)), second
    return first, second


def _cases(today: date) -> Iterator[tuple[str, str, Period, Period]]:
    for ways, pairs in ((ID_WAYS, ID_PAIRS), (EN_WAYS, EN_PAIRS)):
        for way, name, ((a, b), (first, second)) in product(ways, NAMES, pairs.items()):
            both = period_of_word(first, today), period_of_word(second, today)
            periods = _same_days(*both, today, is_month=first.endswith("month"))
            yield way.format(name=name, a=a, b=b), name, *periods


@pytest.mark.parametrize("today", DAYS)
def test_a_comparison_reads_both_periods_cut_to_the_same_days(today: date) -> None:
    asked = RecipeAsked(today)
    failures = list[str]()
    for question, name, first, second in _cases(today):
        found = read_comparison(question, asked)
        reading = found[0] if found else None
        expected = ("compare", (name,), first, second)
        got = (
            None
            if reading is None
            else (reading.asking, reading.names, reading.period, reading.compared_with)
        )
        if got != expected or checked(read_recipes(question, asked)):
            failures.append(f"{question!r} on {today}: {got} (expected {expected})")
    assert not failures, failures[:SHOWN_FAILURES]


@pytest.mark.parametrize("today", DAYS)
def test_a_comparison_with_a_word_that_changes_it_goes_to_the_ai(today: date) -> None:
    asked = RecipeAsked(today)
    failures = list[str]()
    for turned, name, (a, b) in product(TURNED, NAMES, [*ID_PAIRS, *EN_PAIRS]):
        question = turned.format(name=name, a=a, b=b)
        if read_comparison(question, asked) or checked(read_recipes(question, asked)):
            failures.append(question)
    assert not failures, failures[:SHOWN_FAILURES]


def test_a_cut_period_is_said_to_be_the_same_days() -> None:
    mid_month = RecipeAsked(date(2026, 12, 15))

    reading = read_comparison("kopi bulan ini vs bulan lalu", mid_month)[0]

    assert reading.compared_with == Period(date(2026, 11, 1), date(2026, 11, 15))
    assert reading.is_same_days is True


def test_the_change_per_category_counts_a_category_one_period_lacks_as_nothing() -> None:
    this_month = {("Makan", "IDR"): 495_000, ("Transport", "IDR"): 1_708_000}
    last_month = {("Makan", "IDR"): 60_000, ("Belanja", "IDR"): 29_000}
    keys = [("Makan", "IDR"), ("Transport", "IDR"), ("Belanja", "IDR")]

    found = changes(this_month, last_month, keys)

    assert found == {
        ("Makan", "IDR"): 435_000,
        ("Transport", "IDR"): 1_708_000,
        ("Belanja", "IDR"): -29_000,
    }
