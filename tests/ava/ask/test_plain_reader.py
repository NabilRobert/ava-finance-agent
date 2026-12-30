"""D125: code reads a money question only when it knows every word, else the agent does."""

from datetime import date

import pytest

from ava.ask.plain_periods import Period
from ava.ask.plain_reader import Asked, PlainQuestion, read_plain
from ava.metadata.vocabulary import EntryDirection

TODAY = date(2026, 12, 27)  # a Sunday
THIS_MONTH = Period(date(2026, 12, 1), TODAY)
LAST_MONTH = Period(date(2026, 11, 1), date(2026, 11, 30))
SPENDING, INCOME = EntryDirection.SPENDING, EntryDirection.INCOME


def read(
    question: str, is_follow_up: bool = False, is_business: bool = False
) -> PlainQuestion | None:
    return read_plain(question, Asked(TODAY, ("Kopi Kantor",), is_follow_up, is_business))


@pytest.mark.parametrize(
    "question",
    ["berapa pengeluaran bulan ini?", "total spent this month", "今月いくら使った？"],
)
def test_spending_this_month_is_read_in_each_language(question: str) -> None:
    assert read(question) == PlainQuestion("total", THIS_MONTH, SPENDING)


@pytest.mark.parametrize("question", ["pemasukan bulan lalu", "income last month", "先月の収入"])
def test_income_last_month_is_read_in_each_language(question: str) -> None:
    assert read(question) == PlainQuestion("total", LAST_MONTH, INCOME)


@pytest.mark.parametrize("question", ["sisa", "what's left", "残りは？"])
def test_left_with_no_period_means_this_month(question: str) -> None:
    assert read(question) == PlainQuestion("left", THIS_MONTH)


def test_a_built_in_category_is_named_in_another_language() -> None:
    expected = PlainQuestion("category", LAST_MONTH, None, "Makan")
    assert read("how much on food last month") == expected
    assert read("先月の食費") == expected


def test_an_own_category_is_read_by_its_name() -> None:
    assert read("kopi kantor bulan ini") == PlainQuestion(
        "category", THIS_MONTH, None, "Kopi Kantor"
    )


def test_every_category_is_read_from_per_kategori() -> None:
    assert read("pengeluaran per kategori bulan ini") == PlainQuestion(
        "categories", THIS_MONTH, SPENDING
    )


def test_biggest_with_a_number_takes_that_many() -> None:
    assert read("top 3 expenses last month") == PlainQuestion(
        "biggest", LAST_MONTH, SPENDING, None, 3
    )


def test_biggest_with_no_number_is_the_one_and_with_a_plural_five() -> None:
    assert read("pengeluaran terbesar bulan lalu") == PlainQuestion("biggest", LAST_MONTH, SPENDING)
    plural = read("biggest expenses last month")
    assert plural is not None and plural.count == 5


def test_a_named_month_and_year_is_that_whole_month() -> None:
    december_2025 = Period(date(2025, 12, 1), date(2025, 12, 31))
    assert read("pengeluaran desember 2025") == PlainQuestion("total", december_2025, SPENDING)
    assert read("2025年12月の支出") == PlainQuestion("total", december_2025, SPENDING)


@pytest.mark.parametrize(
    "question",
    [
        "kopi bulan ini",  # a shop or item name
        "berapa rata-rata pengeluaran bulan ini",  # an average
        "pengeluaran bulan ini dibanding bulan lalu",  # a comparison
        "sisa KPR",  # a holding
        "how did i blow so much last month",
    ],
)
def test_one_unknown_word_sends_the_question_to_the_agent(question: str) -> None:
    assert read(question) is None


@pytest.mark.parametrize(
    "question",
    [
        "pengeluaran",  # no period
        "pengeluaran bulan ini bulan lalu",  # two periods
        "pengeluaran bulan ini 2025",  # a period word with a year
        "pengeluaran desember 2027",  # not begun yet
    ],
)
def test_no_period_or_more_than_one_sends_the_question_to_the_agent(question: str) -> None:
    assert read(question) is None


@pytest.mark.parametrize(
    "question",
    [
        "sisa makan bulan ini",  # left of a category means nothing
        "makan transport bulan ini",  # two categories
        "pengeluaran pemasukan bulan ini",  # both sides
        "5 pengeluaran bulan ini",  # a count without "biggest"
        "top 20 expenses this month",  # more than the table shows
    ],
)
def test_words_that_do_not_fit_one_question_send_it_to_the_agent(question: str) -> None:
    assert read(question) is None


def test_a_word_that_is_also_a_category_is_no_answer() -> None:
    assert read("total belanja bulan ini") is None


def test_an_own_category_named_like_a_table_word_is_no_answer() -> None:
    clashing = Asked(TODAY, ("Bulan Ini",))
    assert read_plain("pengeluaran bulan ini", clashing) is None


def test_a_bare_period_in_a_follow_up_leans_on_earlier_turns() -> None:
    assert read("berapa bulan lalu", is_follow_up=True) is None
    assert read("berapa bulan lalu") == PlainQuestion("total", LAST_MONTH, SPENDING)


def test_a_full_question_is_read_in_a_follow_up_too() -> None:
    assert read("pengeluaran bulan lalu", is_follow_up=True) is not None


def test_a_bare_period_with_no_how_much_is_no_answer() -> None:
    assert read("bulan ini?") is None


def test_the_business_is_named_only_in_a_business_question() -> None:
    assert read("business spending last month") is None
    business = read("business spending last month", is_business=True)
    assert business == PlainQuestion("total", LAST_MONTH, SPENDING)


def test_a_word_inside_a_longer_word_is_not_read() -> None:
    assert read("topup bulan ini") is None


@pytest.mark.parametrize(
    "question",
    [
        "spending in the last week",
        "how much did I spend the last week",
        "spending in the last month",
        "income over the last year",
        "pengeluaran seminggu terakhir",
        "pengeluaran 7 hari terakhir",
        "pengeluaran sebulan terakhir",
    ],
)
def test_a_rolling_span_goes_to_the_agent_not_the_calendar_one(question: str) -> None:
    """ "In the last week" is the last seven days; no period reads that, so the agent answers
    (ask/rolling_periods.py, shared with the recipes)."""
    assert read(question) is None


@pytest.mark.parametrize(
    ("question", "first"),
    [("spending last week", date(2026, 12, 14)), ("pengeluaran bulan lalu", date(2026, 11, 1))],
)
def test_last_week_and_last_month_stay_the_calendar_ones(question: str, first: date) -> None:
    plain = read(question)

    assert plain is not None and plain.period.first == first
