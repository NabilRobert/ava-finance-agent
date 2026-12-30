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

# Mid-month, a month's and a year's end, a short month after, a leap day and the day after it,
# and New Year's Day, whose week began last year.
DAYS: Final = (
    date(2026, 12, 15), date(2026, 12, 31), date(2026, 3, 30), date(2028, 2, 29),
    date(2028, 3, 1), date(2027, 1, 1),
)  # fmt: skip
SHOWN_FAILURES: Final = 20
NAMES: Final = ("kopi", "grab", "netflix", "bensin")
ID_WAYS: Final = (
    "{name} {a} vs {b}", "{name} {a} dibanding {b}", "{name} {a} dibandingkan {b}",
    "berapa {name} {a} dibanding {b}", "{name} {a} sama {b}", "{name} {a} vs {b} naik brp",
    "{name} {a} lebih banyak dari {b}",
    # Tails, links and the period compared with said first (recipes/compare_pieces.py).
    "{name} {a} naik ga dibanding {b}", "{name} {a} lebih banyak dari {b} ga",
    "{name} {a} lebih dari {b} gak sih", "{name} {a} naik dari {b}?", "selisih {name} {a} sama {b}",
    "beda {name} {a} sama {b} brp", "selisih {name} antara {a} dan {b}",
    "dibanding {b}, {name} {a} gimana", "lebih banyak mana {name} {a} atau {b}",
    "{name} {a} turun ga dari {b}", "bandingin {name} {a} sama {b} dong",
    # Which of the two was more, said casually.
    "{name} lebih banyak {a} atau {b}", "{name} banyakan {a} apa {b}",
    "gede mana {name} {a} sama {b}", "{name} {a} sama {b} banyakan mana",
    "{name} lebih mahal {a} ato {b}", "lebih gede mana {name} {a} atau {b}",
    # A comparative before its subject still compares (bug 224).
    "lebih banyak {name} {a} dibanding {b}", "lebih sedikit {name} {a} dibanding {b}",
)  # fmt: skip
EN_WAYS: Final = (
    "{name} {a} vs {b}", "{name} {a} compared to {b}", "how much {name} {a} compared with {b}",
    "did i spend more on {name} {a} than {b}",
    "is {name} {a} up from {b}", "{name} {a} more than {b} or not",
    "difference in {name} between {a} and {b}", "compared to {b}, how much {name} {a}",
    "was {name} more {a} or {b}", "is {name} higher {a} than {b}",
    "did {name} go up {a} compared to {b}", "has {name} gone down {a} compared to {b}",
    "more {name} {a} than {b}", "less {name} {a} than {b}",  # bug 224
)  # fmt: skip
# No subject but a word that means spending: all spending is compared.
ID_SPENDING_WAYS: Final = (
    "{a} lebih boros dari {b} ga", "{a} lebih boros ga dibanding {b}",
    "aku lebih boros {a} atau {b}", "lebih boros mana {a} atau {b}",
    "{a} lebih hemat ga dari {b}",
)  # fmt: skip
EN_SPENDING_WAYS: Final = ("did i spend more {a} than {b}", "did i spend less {a} than {b}")
# One period, after the comparing word: the other is this one ("naik dari bulan lalu").
ID_ONE_PERIOD_WAYS: Final = (
    "{name} naik ga dari {b}", "{name} naik dari {b}", "{name} lebih banyak dari {b} ga",
    "{name} lebih dari {b}", "lebih boros dari {b} ga",
)  # fmt: skip
EN_ONE_PERIOD_WAYS: Final = (
    "is my {name} up from {b}",
    "{name} vs {b}",
    "am i spending more than {b}",
)
ID_PAIRS: Final[dict[tuple[str, str], tuple[PeriodWord, PeriodWord]]] = {
    ("bulan ini", "bulan lalu"): ("this_month", "last_month"),
    ("minggu ini", "minggu lalu"): ("this_week", "last_week"),
    ("hari ini", "kemarin"): ("today", "yesterday"),
    ("bulan lalu", "bulan ini"): ("last_month", "this_month"),
    # Chat short forms of "bulan lalu" and "minggu lalu".
    ("bln ini", "bln kemaren"): ("this_month", "last_month"),
    ("bulan ini", "bulan kmrn"): ("this_month", "last_month"),
    ("mgg ini", "minggu kmrn"): ("this_week", "last_week"),
}
# This period alone, beside a word that it rose: the other is the one before it.
ID_RISE_WAYS: Final = (
    "{name} {a} naik ga", "{name} {a} naik ga sih", "{name} {a} turun ga", "apa {name} {a} naik",
    "{name} {a} lebih banyak ga", "{name} naik ga {a}", "{name} {a} banyakan ga",
)  # fmt: skip
EN_RISE_WAYS: Final = (
    "did {name} go up {a}", "is {name} higher {a}", "has {name} gone up {a}",
    "did {name} go down {a}",
)  # fmt: skip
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
    # The words compare_pieces.py reads, out of their place.
    "{name} from {b}", "{name} dari {b}", "{name} lebih dari 50rb {a}", "{name} more than 50k {a}",
    "{name} antara {a} dan {b}", "{name} between {a} and {b}",
    "aku boros ga {a}", "{name} {a} ga naik dibanding {b}",
    "mana yang lebih boros, {name} atau gojek {a}",
    "{name} {a} vs {b} yang ga pake susu", "pemasukan {a} lebih boros dari {b}",
    "which is more, {name} {a} or {b}", "{name} lebih dari 50rb {a} vs {b}",
    "gaji {a} lebih boros dari {b}", "gimana {name} {a} vs {b} kalo tanpa susu",
    # A rise with nothing named to compare with, out of its place.
    "{name} bulan lalu naik", "{name} minggu lalu naik ga", "did {name} go up last month",
    "{name} {a} naik dibanding", "{name} sama teh {a} naik ga", "{name} {a} naik berapa persen",
    "{name} {a} naik dari 50rb", "{name} {a} lebih banyak dari teh", "{name} {a} apa {b}",
    "gede mana {name} {a}", "{name} {a} banyakan mana",
    # A rise before its subject is another verb: riding, an engine overhaul (bug 218).
    "naik {name} {a}", "berapa naik {name} {a}", "ongkos naik {name} {a}", "turun {name} {a}",
    # "Naik" or "turun" right before a name, whatever stands before it (bug 223).
    "anak naik {name} {a}", "anak naik {name} {a} berapa", "adik turun {name} {a}",
    "tiket naik {name} {a} berapa", "biaya naik {name} {a}",
    # A one-word rise short of the end is part of a name: "make up", "down payment" (bug 219).
    "make up {a}", "check up {a}", "down payment {a}", "{name} up {a}", "{name} rose {a}",
)  # fmt: skip


def _same_point(other: Period, running: Period, unit: str) -> Period:
    """Written again from the brief: a year to the same date (a missing 29 February is the
    28th), a month or week to as many days from its first as the running one has run."""
    if unit == "year":
        try:
            last = running.last.replace(year=other.first.year)
        except ValueError:  # 29 February in a year without it
            last = date(other.first.year, 2, 28)
    else:
        last = other.first + timedelta(days=(running.last - running.first).days)
    return Period(other.first, min(last, other.last))


def _same_days(first: Period, second: Period, today: date, unit: str) -> tuple[Period, Period]:
    """The other period cut to a running one's days; days whole."""
    if unit == "day":
        return first, second
    if first.last == today:
        return first, _same_point(second, first, unit)
    if second.last == today:
        return _same_point(first, second, unit), second
    return first, second


def _unit_of(word: PeriodWord) -> str:
    for unit in ("year", "month", "week"):
        if word.endswith(unit):
            return unit
    return "day"


def _periods(first: PeriodWord, second: PeriodWord, today: date) -> tuple[Period, Period]:
    both = period_of_word(first, today), period_of_word(second, today)
    return _same_days(*both, today, _unit_of(first))


type Case = tuple[str, tuple[str, ...], Period, Period]


def _rise_cases(today: date) -> Iterator[Case]:
    for ways, pairs in ((ID_RISE_WAYS, ID_PAIRS), (EN_RISE_WAYS, EN_PAIRS)):
        for way, name, ((a, _), (first, second)) in product(ways, NAMES, pairs.items()):
            if first.startswith(("this", "today")):  # only these imply the one before
                yield way.format(name=name, a=a), (name,), *_periods(first, second, today)


def _cases(today: date) -> Iterator[Case]:
    yield from _rise_cases(today)
    for ways, pairs in ((ID_WAYS, ID_PAIRS), (EN_WAYS, EN_PAIRS)):
        for way, name, ((a, b), (first, second)) in product(ways, NAMES, pairs.items()):
            yield way.format(name=name, a=a, b=b), (name,), *_periods(first, second, today)
    for ways, pairs in ((ID_SPENDING_WAYS, ID_PAIRS), (EN_SPENDING_WAYS, EN_PAIRS)):
        for way, ((a, b), (first, second)) in product(ways, pairs.items()):
            yield way.format(a=a, b=b), (), *_periods(first, second, today)
    for ways, pairs in ((ID_ONE_PERIOD_WAYS, ID_PAIRS), (EN_ONE_PERIOD_WAYS, EN_PAIRS)):
        for way, name, ((_, b), (first, second)) in product(ways, NAMES, pairs.items()):
            if second.startswith(("last", "yesterday")):  # only these imply the other
                question = way.format(name=name, b=b)
                names = (name,) if "{name}" in way else ()
                yield question, names, *_periods(first, second, today)


@pytest.mark.parametrize("today", DAYS)
def test_a_comparison_reads_both_periods_cut_to_the_same_days(today: date) -> None:
    asked = RecipeAsked(today)
    failures = list[str]()
    for question, names, first, second in _cases(today):
        found = read_comparison(question, asked)
        reading = found[0] if found else None
        expected = ("compare", names, first, second)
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


@pytest.mark.parametrize(
    "question",
    [
        "boros bulan lalu", "hemat bulan ini", "boros last month",
        # A lone period that is this one implies no other.
        "kopi naik dari bulan ini", "coffee up from this week", "kopi vs hari ini",
    ],
)  # fmt: skip
def test_one_period_that_implies_no_other_is_no_comparison(question: str) -> None:
    # "boros bulan lalu" asks about one month; read as a name it is only a name's total.
    # Only a period before this one implies the other ("naik dari bulan lalu").
    assert read_comparison(question, RecipeAsked(date(2026, 12, 15))) == ()


WEEK: Final = "kopi minggu ini vs minggu lalu"
YEAR: Final = "kopi tahun ini vs tahun lalu"


@pytest.mark.parametrize(
    ("question", "today", "compared_with"),
    [
        # Monday and Tuesday against last Monday and Tuesday, not all of last week.
        (WEEK, date(2026, 12, 29), (date(2026, 12, 21), date(2026, 12, 22))),
        ("kopi minggu ini naik ga", date(2026, 12, 29), (date(2026, 12, 21), date(2026, 12, 22))),
        # A week across New Year: Monday 28 December to Friday 1 January.
        (WEEK, date(2027, 1, 1), (date(2026, 12, 21), date(2026, 12, 25))),
        # A year to the same date, not the same count of days: 29 February is in 2028 only.
        (YEAR, date(2028, 3, 1), (date(2027, 1, 1), date(2027, 3, 1))),
        ("kopi tahun ini naik ga", date(2028, 2, 29), (date(2027, 1, 1), date(2027, 2, 28))),
        ("coffee this year vs last year", date(2027, 1, 5), (date(2026, 1, 1), date(2026, 1, 5))),
    ],
)  # fmt: skip
def test_a_running_week_or_year_is_compared_with_the_same_days(
    question: str, today: date, compared_with: tuple[date, date]
) -> None:
    reading = read_comparison(question, RecipeAsked(today))[0]

    assert reading.compared_with == Period(*compared_with)
    assert reading.is_same_days is True


def test_a_year_on_its_last_day_is_compared_whole_and_not_said_to_be_cut() -> None:
    reading = read_comparison("kopi tahun ini vs tahun lalu", RecipeAsked(date(2026, 12, 31)))[0]

    assert reading.compared_with == Period(date(2025, 1, 1), date(2025, 12, 31))
    assert reading.is_same_days is False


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
