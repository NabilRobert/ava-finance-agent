"""The recipe reader (D155) reads an entries question into checked readings, or into none
when code isn't sure: every word that carries meaning used, nothing else assumed but a
period no one named. Indonesian first, then English; made-up questions only."""

from dataclasses import replace
from datetime import date

import pytest

from ava.ask.plain_periods import Period
from ava.ask.recipes.blocks import Only
from ava.ask.recipes.checks import checked, passes_checks
from ava.ask.recipes.reading import Asking, Reading, RecipeAsked, read_recipes
from ava.metadata.vocabulary import EntryDirection

TODAY = date(2026, 12, 29)
THIS_MONTH = Period(date(2026, 12, 1), TODAY)
LAST_MONTH = Period(date(2026, 11, 1), date(2026, 11, 30))
SPENDING, INCOME = EntryDirection.SPENDING, EntryDirection.INCOME
ASKED = RecipeAsked(TODAY)


def _readings(question: str, asked: RecipeAsked = ASKED) -> tuple[Reading, ...]:
    return checked(read_recipes(question, asked))


def _only(question: str, asked: RecipeAsked = ASKED) -> Reading:
    [reading] = _readings(question, asked)
    return reading


def _total(names: tuple[str, ...], period: Period | None, *, assumed: bool = False) -> Reading:
    return Reading("total", SPENDING, period, assumed, names)


def _asks(asking: Asking, names: tuple[str, ...], period: Period, count: int = 1) -> Reading:
    """A reading with a period named, of the spending side."""
    return Reading(asking, SPENDING, period, False, names, count=count)


SEPTEMBER = Period(date(2026, 9, 1), date(2026, 9, 30))
FREELANCE = ("freelance",)


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("berapa kopi?", _total(("kopi",), THIS_MONTH, assumed=True)),
        ("brp total grab sm gojek", _total(("grab", "gojek"), THIS_MONTH, assumed=True)),
        ("gojek bulan lalu berapa", _total(("gojek",), LAST_MONTH)),
        ("berapa kopi selama ini", _total(("kopi",), None)),
        ("berapa pengeluaranku?", _total((), THIS_MONTH, assumed=True)),
        ("kpn terakhir beli bensin", Reading("last", SPENDING, None, names=("bensin",))),
        ("berapa kali beli kopi bulan ini", _asks("count", ("kopi",), THIS_MONTH)),
        ("3 grab terbesar bulan lalu", _asks("biggest", ("grab",), LAST_MONTH, 3)),
        ("daftar kopi bulan ini", _asks("list", ("kopi",), THIS_MONTH, 10)),
        ("pemasukan freelance bulan lalu", Reading("total", INCOME, LAST_MONTH, names=FREELANCE)),
        ("How much did I spend at Coffee in September 2026?", _total(("coffee",), SEPTEMBER)),
        ("When did I last pay for Spotify?", Reading("last", SPENDING, None, names=("spotify",))),
        ("how many times did I buy coffee this month", _asks("count", ("coffee",), THIS_MONTH)),
    ],
)  # fmt: skip
def test_a_question_is_read_into_its_recipe(question: str, expected: Reading) -> None:
    assert _only(question) == expected


@pytest.mark.parametrize(
    "question",
    [
        "berapa kopi selain starbucks",  # leaving something out: no block does it yet
        "kopi yang belum dibayar",  # not yet: Yosan keeps no due dates
        "grab lebih dari 50rb",  # above an amount
        "rata-rata makan siang berapa",  # an average: no block yet
        "kenapa kopi mahal",  # why: the AI's
        "kopi bulan ini vs bulan lalu",  # comparing
        "pengeluaran 3 bulan terakhir",  # a span the periods don't read yet
        "berapa emasku",  # holdings: another reader's
        "berapa harga paket",  # Yosan's plan
        "kopi di indomaret berapa",  # coffee AT indomaret, not either
        "kopi bulan ini dan bulan lalu",  # "dan" joins no two names
        "berapa?",  # unclear to a person too
        "kopi?",  # nothing asked and no period: maybe not a question
        "kapan beli kopi",  # a date, but not the last time
        "terakhir beli kopi 3",  # a count with the last time
        "berapa pengeluaran usaha",  # the business, in a personal chat
        "sisa kopi bulan ini",  # what is left: D125's, never by name
        "what did I spend on coffee except starbucks",
        "how much more did I spend on grab than gojek",
    ],
)
def test_a_question_code_is_not_sure_of_has_no_reading(question: str) -> None:
    assert _readings(question) == ()


def test_a_question_naming_no_period_after_earlier_turns_has_no_reading() -> None:
    """ "teh?" after "kopi bulan lalu?" means last month: the AI sees the earlier turns."""
    assert _readings("berapa teh?", replace(ASKED, has_earlier_turns=True)) == ()


def test_a_question_naming_its_period_is_read_after_earlier_turns_too() -> None:
    asked = replace(ASKED, has_earlier_turns=True)

    assert _only("berapa teh bulan lalu", asked).period == LAST_MONTH


def test_a_business_question_is_read_in_the_business_s_own_chat() -> None:
    asked = replace(ASKED, is_business=True)

    assert _only("berapa pengeluaran usaha bulan lalu", asked).period == LAST_MONTH


def test_belanja_is_read_both_as_the_category_and_as_spending() -> None:
    readings = _readings("berapa total belanja di indomaret")

    assert [reading.category for reading in readings] == [None, "Belanja"]


def test_a_category_beside_a_name_is_read_both_apart_and_as_one_name() -> None:
    readings = _readings("berapa makan siang bulan ini")

    assert [(r.category, r.names) for r in readings] == [
        ("Makan", ("siang",)),
        (None, ("makan siang",)),
    ]


def test_a_name_s_group_is_counted_with_it() -> None:
    names = _only("berapa kopi?").recipe()[1]

    assert isinstance(names, Only)
    assert names.values == ("kopi", "coffee")


@pytest.mark.parametrize(
    "doctored",
    [
        Reading("total", SPENDING, THIS_MONTH, True, ()),  # "kopi" left unused
        Reading("total", SPENDING, THIS_MONTH, True, ("kopi", "teh")),  # a name not asked
        Reading("count", SPENDING, THIS_MONTH, True, ("kopi",)),  # a count not asked
        Reading("total", SPENDING, LAST_MONTH, False, ("kopi",)),  # a period not asked
        Reading("total", SPENDING, THIS_MONTH, False, ("kopi",)),  # assumed, not said
    ],
)
def test_the_checks_refuse_a_reading_that_doesn_t_fit_the_words(doctored: Reading) -> None:
    read = read_recipes("berapa kopi?", ASKED)

    assert not passes_checks(read.pieces, doctored)


@pytest.mark.parametrize(
    "question",
    [
        "berapa kopi seminggu terakhir",
        "berapa kopi 7 hari terakhir",
        "pengeluaran sepekan terakhir",
        "grab minggu terakhir berapa",
        "how much coffee in the last week",
        "how much on coffee the past week",
        "spending over the last 7 days",
    ],
)
def test_the_last_seven_days_go_to_the_ai(question: str) -> None:
    """People mean the last seven days, and no period reads that yet."""
    assert _readings(question) == ()


@pytest.mark.parametrize("question", ["berapa kopi minggu lalu", "how much coffee last week"])
def test_last_week_is_the_calendar_week(question: str) -> None:
    last_week = Period(date(2026, 12, 21), date(2026, 12, 27))  # Monday to Sunday

    assert _only(question).period == last_week
