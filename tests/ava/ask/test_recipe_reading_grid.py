"""The recipe reader on a generated grid of everyday questions (D155): thousands of made-up
ones, built from ways of asking, names, periods and endings, so a fault shows across the
grid rather than in the few sentences a person thinks of. Each grid asserts every question
at once and prints the first failures."""

from collections.abc import Iterator
from datetime import date
from itertools import product
from typing import Final, Literal

from ava.ask.plain_periods import Period, period_of_word
from ava.ask.plain_words import PeriodWord
from ava.ask.recipes.checks import checked
from ava.ask.recipes.reading import Reading, RecipeAsked, read_recipes
from ava.metadata.vocabulary import EntryDirection

TODAY: Final = date(2026, 12, 29)
ASKED: Final = RecipeAsked(TODAY)
SHOWN_FAILURES: Final = 20
NAMES: Final = ("kopi", "grab", "gojek", "spotify", "netflix", "indomaret", "tokopedia", "shopee")
# Besides a period word: "every date" for "selama ini" and "ever"; "assumed" for no period
# named, which is this month, said in the answer.
type GridPeriod = PeriodWord | Literal["every date", "assumed"]

ID_ASKING: Final = (
    "berapa {name}{period}",
    "{name}{period} berapa",
    "brp {name}{period}",
    "total {name}{period}",
    "habis berapa buat {name}{period}",
    "{name} abis berapa{period}",
    "berapa yang keluar buat {name}{period}",
    "isi {name}{period} berapa",
)
EN_ASKING: Final = (
    "how much did i spend on {name}{period}",
    "how much {name}{period}",
    "total {name}{period}",
    "how much did {name} cost{period}",
)
ID_PERIODS: Final[dict[str, GridPeriod]] = {
    "": "assumed", " bulan ini": "this_month", " bulan lalu": "last_month",
    " minggu ini": "this_week", " hari ini": "today", " kemarin": "yesterday",
    " selama ini": "every date",
}  # fmt: skip
EN_PERIODS: Final[dict[str, GridPeriod]] = {
    "": "assumed", " this month": "this_month", " last month": "last_month",
    " this week": "this_week", " today": "today", " yesterday": "yesterday", " ever": "every date",
}  # fmt: skip
ID_ENDINGS: Final = ("", "?", " dong", " ya")
EN_ENDINGS: Final = ("", "?")

# Each turns a question code should read into one it must not: a word that changes the
# meaning, a holding, or a two-meaning word with no asking word beside it.
ID_TURNED: Final = (
    "{question} selain starbucks", "{question} kecuali starbucks", "{question} lebih dari 50rb",
    "rata-rata {question}", "{question} yang belum", "{question} dibanding bulan lalu",
    "{question} sebelum april", "{question} setelah gajian", "{question} sesudah tanggal 5",
)  # fmt: skip
EN_TURNED: Final = (
    "{question} except starbucks", "{question} more than 50", "average {question}",
    "why {question}", "{question} before april", "{question} after payday",
)  # fmt: skip
# Part of a period before the period word: the first or last days, never a name "kopi awal".
PARTS_OF_A_PERIOD: Final = (
    "awal {period}", "akhir {period}", "pertengahan {period}", "early {period}",
    "late {period}", "the end of {period}", "the start of {period}",
    "the beginning of {period}", "mid {period}",
)  # fmt: skip
TWO_MEANINGS_ALONE: Final = (
    "{name} habis{period}", "{name} abis{period}", "{name} keluar{period}",
    "uang masuk{period}", "{name} went out{period}", "{name} came in{period}",
)  # fmt: skip


def _expected_period(word: GridPeriod) -> tuple[Period | None, bool]:
    if word == "every date":
        return None, False
    if word == "assumed":
        return period_of_word("this_month", TODAY), True
    return period_of_word(word, TODAY), False


def grid_of(
    asking: tuple[str, ...], periods: dict[str, GridPeriod], endings: tuple[str, ...]
) -> Iterator[tuple[str, Reading]]:
    for template, name, (said, word), ending in product(asking, NAMES, periods.items(), endings):
        period, is_assumed = _expected_period(word)
        question = template.format(name=name, period=said) + ending
        yield question, Reading("total", EntryDirection.SPENDING, period, is_assumed, (name,))


def _misread(questions: Iterator[tuple[str, Reading]]) -> tuple[int, list[str]]:
    count, failures = 0, list[str]()
    for question, expected in questions:
        count += 1
        readings = checked(read_recipes(question, ASKED))
        if not readings or readings[0] != expected:
            failures.append(f"{question!r}: {readings[:1]}")
    return count, failures


def _read_anyway(questions: Iterator[str]) -> tuple[int, list[str]]:
    count, failures = 0, list[str]()
    for question in questions:
        count += 1
        if checked(read_recipes(question, ASKED)):
            failures.append(repr(question))
    return count, failures


def test_every_everyday_indonesian_total_on_the_grid_is_read_right() -> None:
    count, failures = _misread(grid_of(ID_ASKING, ID_PERIODS, ID_ENDINGS))

    assert count > 1_000
    assert failures == [], failures[:SHOWN_FAILURES]


def test_every_everyday_english_total_on_the_grid_is_read_right() -> None:
    count, failures = _misread(grid_of(EN_ASKING, EN_PERIODS, EN_ENDINGS))

    assert count > 300
    assert failures == [], failures[:SHOWN_FAILURES]


def test_a_grid_question_with_a_word_that_changes_it_is_never_read() -> None:
    turned = (
        turn.format(question=question)
        for turns, grid in (
            (ID_TURNED, grid_of(ID_ASKING, ID_PERIODS, ("",))),
            (EN_TURNED, grid_of(EN_ASKING, EN_PERIODS, ("",))),
        )
        for (question, _), turn in product(grid, turns)
    )

    count, failures = _read_anyway(turned)

    assert count > 2_000
    assert failures == [], failures[:SHOWN_FAILURES]


def test_a_two_meaning_word_with_no_asking_word_decides_nothing() -> None:
    """ "kopi habis" is the coffee running out; "berapa" makes it a question of money."""
    periods = (*ID_PERIODS, *EN_PERIODS)
    alone = (
        template.format(name=name, period=period) + ending
        for template, name, period, ending in product(
            TWO_MEANINGS_ALONE, NAMES, periods, ID_ENDINGS
        )
    )

    count, failures = _read_anyway(alone)

    assert count > 1_000
    assert failures == [], failures[:SHOWN_FAILURES]


def test_a_part_of_a_period_is_never_read_into_a_name() -> None:
    asked = (
        f"{name} {part.format(period=period)}"
        for name, part, period in product(NAMES, PARTS_OF_A_PERIOD, ("bulan ini", "last month"))
    )

    count, failures = _read_anyway(asked)

    assert count > 100
    assert failures == [], failures[:SHOWN_FAILURES]
