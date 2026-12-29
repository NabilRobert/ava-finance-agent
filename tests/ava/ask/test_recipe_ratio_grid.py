"""Shares and averages on a generated grid (D155): ways of asking, names and named periods.
A word that changes the meaning, no period named, no subject for a share, or a period
holding fewer than two of an average's unit must leave the question to the AI."""

from datetime import date
from itertools import product
from typing import Final

import pytest

from ava.ask.plain_periods import Period, period_of_word
from ava.ask.plain_words import PeriodWord
from ava.ask.recipes.checks import checked
from ava.ask.recipes.reading import Per, RecipeAsked, read_recipes
from ava.ask.recipes.reading_compare import read_comparison
from ava.ask.recipes.reading_ratio import read_ratio

TODAY: Final = date(2026, 12, 30)
SHOWN_FAILURES: Final = 20
NAMES: Final = ("kopi", "grab", "netflix", "bensin")
SHARE_WAYS: Final = (
    "berapa persen {name} {period}", "{name} berapa persen dari total {period}",
    "porsi {name} dr pengeluaran {period}", "persentase {name} {period}",
    "what share of my spending was {name} {period}", "what percentage is {name} {period}",
)  # fmt: skip
AVERAGE_WAYS: Final[dict[str, Per]] = {
    "rata2 {name} per hari {period}": "day", "rata-rata {name} sehari {period}": "day",
    "rata rata {name} per minggu {period}": "week", "average daily {name} {period}": "day",
    "average {name} per week {period}": "week", "rerata {name} per bulan {period}": "month",
    "{name} on average per month {period}": "month",
}  # fmt: skip
PERIODS: Final[dict[str, PeriodWord]] = {
    "bulan ini": "this_month", "bulan lalu": "last_month", "tahun lalu": "last_year",
    "this month": "this_month", "last month": "last_month", "last year": "last_year",
    "tahun ini": "this_year", "this year": "this_year",
}  # fmt: skip
# Months that have wholly passed: an average per month over a running one isn't one.
WHOLE_MONTHS: Final = frozenset({"last_year"})
TURNED: Final = (
    "berapa persen {name} {period} tanpa susu", "berapa persen {name}", "berapa persen {period}",
    "rata2 {name} per hari", "rata2 {name} {period}", "rata2 {name} per hari per minggu {period}",
    "berapa persen rata2 {name} per hari {period}", "berapa kali {name} per hari {period}",
    "average {name} per day except starbucks {period}", "berapa persen {name} vs grab {period}",
    "rata2 {name} per hari hari ini", "rata2 {name} per minggu minggu ini",
    "berapa persen pengeluaran {period}", "what share of my spending {period}",
)  # fmt: skip


def _is_read_elsewhere(question: str, asked: RecipeAsked) -> bool:
    return bool(checked(read_recipes(question, asked)) or read_comparison(question, asked))


def _expected_period(word: PeriodWord) -> Period:
    return period_of_word(word, TODAY)


def test_a_share_reads_its_name_and_period() -> None:
    asked = RecipeAsked(TODAY)
    failures = list[str]()
    for way, name, (said, word) in product(SHARE_WAYS, NAMES, PERIODS.items()):
        question = way.format(name=name, period=said)
        found = read_ratio(question, asked)
        got = (found[0].asking, found[0].names, found[0].period) if found else None
        expected = ("share", (name,), _expected_period(word))
        if got != expected or _is_read_elsewhere(question, asked):
            failures.append(f"{question!r}: {got} (expected {expected})")
    assert not failures, failures[:SHOWN_FAILURES]


def test_an_average_reads_its_unit_and_needs_whole_months() -> None:
    asked = RecipeAsked(TODAY)
    failures = list[str]()
    for (way, per), name, (said, word) in product(AVERAGE_WAYS.items(), NAMES, PERIODS.items()):
        question = way.format(name=name, period=said)
        found = read_ratio(question, asked)
        got = (found[0].asking, found[0].names, found[0].period, found[0].per) if found else None
        is_divisible = per != "month" or word in WHOLE_MONTHS
        expected = ("average", (name,), _expected_period(word), per) if is_divisible else None
        if got != expected or _is_read_elsewhere(question, asked):
            failures.append(f"{question!r}: {got} (expected {expected})")
    assert not failures, failures[:SHOWN_FAILURES]


@pytest.mark.parametrize("today", [TODAY, date(2026, 12, 1), date(2026, 3, 9)])
def test_a_share_or_average_with_a_word_that_changes_it_goes_to_the_ai(today: date) -> None:
    asked = RecipeAsked(today)
    failures = list[str]()
    for turned, name, said in product(TURNED, NAMES, PERIODS):
        question = turned.format(name=name, period=said)
        if read_ratio(question, asked) or _is_read_elsewhere(question, asked):
            failures.append(question)
    assert not failures, failures[:SHOWN_FAILURES]
