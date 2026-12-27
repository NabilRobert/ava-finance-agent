"""D125's second round: everyday spellings of the same words are read, and words with a
second meaning still send the question to the agent."""

import collections
from datetime import date

import pytest

from ava.ask import plain_words as words
from ava.ask.plain_periods import Period
from ava.ask.plain_reader import Asked, PlainQuestion, read_plain
from ava.ask.plain_tokens import normalized
from ava.metadata.vocabulary import EntryDirection

TODAY = date(2026, 12, 27)  # a Sunday
YESTERDAY = Period(date(2026, 12, 26), date(2026, 12, 26))
THIS_MONTH = Period(date(2026, 12, 1), TODAY)
LAST_MONTH = Period(date(2026, 11, 1), date(2026, 11, 30))
THIS_YEAR = Period(date(2026, 1, 1), TODAY)
SPENDING, INCOME = EntryDirection.SPENDING, EntryDirection.INCOME


def read(question: str) -> PlainQuestion | None:
    return read_plain(question, Asked(TODAY))


@pytest.mark.parametrize(
    "question", ["kemaren habis berapa", "yday's spending", "きのうの支出", "spending yesterday"]
)
def test_yesterday_is_read_in_its_everyday_spellings(question: str) -> None:
    assert read(question) == PlainQuestion("total", YESTERDAY, SPENDING)


@pytest.mark.parametrize(
    "question",
    ["pengeluaran bulan kemaren", "previous month spending", "前月の支出", "せんげつの支出"],
)
def test_last_month_is_read_in_its_everyday_spellings(question: str) -> None:
    assert read(question) == PlainQuestion("total", LAST_MONTH, SPENDING)


@pytest.mark.parametrize(
    "question", ["pengeluaran sepanjang tahun ini", "spending year to date", "年初からの支出"]
)
def test_the_year_so_far_is_this_year(question: str) -> None:
    assert read(question) == PlainQuestion("total", THIS_YEAR, SPENDING)


def test_a_possessive_with_a_curly_apostrophe_is_read() -> None:
    assert read("today\u2019s spending") == read("today's spending") == read("spending today")
    assert read("today\u2019s spending") is not None


def test_half_width_katakana_reads_like_full_width() -> None:
    half_width_total = "\uff84\uff70\uff80\uff99"  # "total" as phones type it in half width
    assert read(f"{half_width_total} 今月の支出") == PlainQuestion("total", THIS_MONTH, SPENDING)


@pytest.mark.parametrize("question", ["pemasukkan bulan ini", "revenue this month", "今月の所得"])
def test_income_is_read_in_its_everyday_spellings(question: str) -> None:
    assert read(question) == PlainQuestion("total", THIS_MONTH, INCOME)


@pytest.mark.parametrize(
    ("question", "category"),
    [
        ("biaya makan bulan ini", "Makan"),
        ("lain lain bulan ini", "Lainnya"),
        ("misc this month", "Lainnya"),
    ],
)
def test_a_category_is_read_from_its_everyday_names(question: str, category: str) -> None:
    read_as = read(question)
    assert read_as is not None
    assert (read_as.shape, read_as.period, read_as.category) == ("category", THIS_MONTH, category)


@pytest.mark.parametrize(
    "question",
    ["split by category this month", "bagi per kategori bulan ini", "今月の費目別の支出"],
)
def test_every_category_is_read_from_its_everyday_phrasings(question: str) -> None:
    read_as = read(question)
    assert read_as is not None
    assert read_as.shape == "categories"


def test_a_superlative_asks_for_the_biggest() -> None:
    assert read("priciest purchases this month") == read("biggest purchases this month")
    assert read("priciest purchases this month") is not None


@pytest.mark.parametrize(
    "question",
    [
        "what's my balance this month",  # a bank balance, which code doesn't know
        "残高 今月",
        "how many expenses this month",  # a count of entries
        "spending past week",  # the last 7 days, not last week
        "big expenses this month",  # "big" also asks whether spending was high
        "今月の支出は高い？",
        "jajan bulan ini",  # a part of Makan, not all of it
    ],
)
def test_a_word_with_a_second_meaning_still_goes_to_the_agent(question: str) -> None:
    assert read(question) is None


def test_no_phrase_is_in_two_tables() -> None:
    tables: dict[str, set[str]] = collections.defaultdict(set)
    for table, phrases in _every_table():
        for phrase in phrases:
            tables[normalized(phrase)].add(table)
    assert {phrase: found for phrase, found in tables.items() if len(found) > 1} == {}


def _every_table() -> list[tuple[str, tuple[str, ...]]]:
    every: list[tuple[str, tuple[str, ...]]] = []
    for measure, phrases in words.MEASURES.items():
        every.append((f"measure {measure}", phrases))
    for period, phrases in words.PERIOD_WORDS.items():
        every.append((f"period {period}", phrases))
    for category, phrases in words.CATEGORY_NAMES.items():
        every.append((f"category {category}", phrases))
    every.extend(
        [
            ("plurals", words.PLURALS),
            ("ambiguous", words.AMBIGUOUS),
            ("business", words.BUSINESS_WORDS),
            ("how much", words.HOW_MUCH),
            ("fillers", words.FILLERS),
            ("category words", words.CATEGORY_WORDS),
            ("counters", words.COUNTERS),
            ("months", tuple(words.MONTH_NAMES)),
            ("counts", tuple(words.COUNT_WORDS)),
        ]
    )
    return every


@pytest.mark.parametrize(
    "question",
    [
        "pengeluaran di atas 5000 bulan ini",  # a threshold: code reads no amounts
        "spending over 100 dollars this month",
        "今月5000円以上の支出",
        "今月100ドル使った？",
        "biggest 5000 expenses this month",  # past the most code lists
    ],
)
def test_a_question_with_an_amount_goes_to_the_agent(question: str) -> None:
    assert read(question) is None
