"""Follow-ups on a generated grid (D155): first questions code reads, each followed by
openers, a changed part and endings, so a fault shows across thousands of made-up
follow-ups. Each must change exactly the part it names; a word that changes the meaning
must leave the follow-up to the AI."""

from collections.abc import Iterator
from dataclasses import replace
from datetime import date
from itertools import product
from typing import Final

from ava.ask.plain_periods import period_of_word
from ava.ask.plain_words import PeriodWord
from ava.ask.recipes.checks import checked
from ava.ask.recipes.follow_ups import follow_up_readings
from ava.ask.recipes.reading import Reading, RecipeAsked, read_recipes
from ava.metadata.vocabulary import EntryDirection

TODAY: Final = date(2026, 12, 29)
ASKED: Final = RecipeAsked(TODAY, ("Makan", "Transport"))
SHOWN_FAILURES: Final = 20
FIRSTS: Final = (
    "berapa kopi bulan ini",
    "grab bulan lalu brp",
    "pengeluaran makan minggu ini",
    "3 grab terbesar bulan ini",
    "how much on netflix this month",
    "berapa kali beli kopi bulan ini",
)
ID_OPENERS: Final = ("kalo ", "kalau ", "gimana kalau ", "terus ", "")
EN_OPENERS: Final = ("and ", "what about ", "how about ", "")
ENDINGS: Final = ("", "?", " dong")
PERIODS: Final[dict[str, PeriodWord]] = {
    "bulan lalu": "last_month", "minggu ini": "this_week", "hari ini": "today",
    "kemarin": "yesterday", "last month": "last_month", "this week": "this_week",
}  # fmt: skip
NAMES: Final = ("bensin", "spotify", "gojek")
# Each makes the follow-up ask what no recipe does, or two things at once.
TURNED: Final = (
    "tanpa kopi", "kecuali grab", "selain bensin", "rata-rata bulan lalu", "yang belum",
    "kenapa bulan lalu", "lebih dari 50rb", "dibanding bulan lalu", "except coffee",
    "the second biggest", "terbesar kedua", "average last month", "emas", "sisa bulan lalu",
    "paling besar terakhir", "bulan lalu sama minggu lalu",
)  # fmt: skip


def _first(question: str) -> Reading:
    readings = checked(read_recipes(question, ASKED))
    assert readings, question
    return readings[0]


def _period_follow_ups() -> Iterator[tuple[str, str, Reading | None]]:
    for first, opener, (said, word), ending in product(
        FIRSTS, ID_OPENERS + EN_OPENERS, PERIODS.items(), ENDINGS
    ):
        last = _first(first)
        changed = replace(last, period=period_of_word(word, TODAY), is_period_assumed=False)
        yield first, f"{opener}{said}{ending}", None if changed == last else changed


def _name_follow_ups() -> Iterator[tuple[str, str, Reading | None]]:
    openers = [opener for opener in ID_OPENERS + EN_OPENERS if opener]  # a bare name: no
    for first, opener, name, ending in product(FIRSTS, openers, NAMES, ENDINGS):
        changed = replace(_first(first), names=(name,), category=None)
        yield first, f"{opener}{name}{ending}", changed


def _failures(cases: Iterator[tuple[str, str, Reading | None]]) -> list[str]:
    failures = list[str]()
    for first, then, expected in cases:
        readings = follow_up_readings(then, ASKED, (_first(first),))
        found = readings[0] if readings else None
        if found != expected:
            failures.append(f"{first!r} then {then!r}: {found} (expected {expected})")
    return failures


def test_a_follow_up_naming_a_period_changes_only_the_period() -> None:
    failures = _failures(_period_follow_ups())
    assert not failures, failures[:SHOWN_FAILURES]


def test_a_follow_up_naming_a_name_changes_only_the_name() -> None:
    failures = _failures(_name_follow_ups())
    assert not failures, failures[:SHOWN_FAILURES]


def test_a_follow_up_with_a_word_that_changes_the_meaning_goes_to_the_ai() -> None:
    cases = (
        (first, f"{opener}{turned}{ending}", None)
        for first, opener, turned, ending in product(
            FIRSTS, ID_OPENERS + EN_OPENERS, TURNED, ENDINGS
        )
    )
    failures = _failures(cases)
    assert not failures, failures[:SHOWN_FAILURES]


def test_a_follow_up_that_changes_nothing_goes_to_the_ai() -> None:
    cases = (
        (first, f"{opener}{same}{ending}", None)
        for first, opener, same, ending in product(
            FIRSTS, ID_OPENERS, ("", "oke", "makasih", "bulan ini"), ENDINGS
        )
        if first.endswith("bulan ini")
    )
    failures = _failures(cases)
    assert not failures, failures[:SHOWN_FAILURES]


def test_a_bare_name_after_an_answer_is_no_follow_up() -> None:
    """ "bensin?" could as well be a new message; "kalo bensin?" is a follow-up."""
    last = _first("berapa kopi bulan ini")

    assert follow_up_readings("bensin?", ASKED, (last,)) == ()
    assert follow_up_readings("kalo bensin?", ASKED, (last,))[0].names == ("bensin",)


def test_a_new_side_after_a_name_is_unclear_so_it_goes_to_the_ai() -> None:
    """ "kalo pemasukan?" after coffee: all income, or coffee's? After all spending, it's
    all income."""
    after_coffee = follow_up_readings("kalo pemasukan?", ASKED, (_first("berapa kopi bulan ini"),))
    after_spending = follow_up_readings(
        "kalo pemasukan?", ASKED, (_first("pengeluaran bulan ini berapa"),)
    )

    assert after_coffee == ()
    assert after_spending[0].side == EntryDirection.INCOME
