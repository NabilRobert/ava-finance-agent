"""A question asking for the entries themselves goes to the agent, which lists them all;
code would give a total and the 3 biggest, so someone with 7 entries would see 3. The
biggest N, per category, what is left and a question naming a total stay with code, since
the answer is the same figure or list either way (D125)."""

from datetime import date

import pytest

from ava.ask.plain_reader import Asked, read_plain

TODAY = date(2026, 12, 27)

ASKS_FOR_ENTRIES = (
    "apa saja pengeluaran hari ini",
    "apa aja pengeluaran bulan ini",
    "rincian pengeluaran minggu ini",
    "daftar tagihan januari",
    "list my expenses this month",
    "show all my expenses this week",
    "show me my expenses this month",
    "今月の支出一覧",
    "今月の支出明細",
    "今月の支出を見せて",
    "先月の出費を見せて",
)

KEPT_WITH_CODE = (
    ("list my 5 biggest expenses this month", "biggest"),
    ("daftar 3 pengeluaran terbesar bulan ini", "biggest"),
    ("rincian per kategori bulan ini", "categories"),
    ("kategori apa saja bulan ini", "categories"),
    ("show me my total spending this month", "total"),
    ("daftar total pengeluaran bulan ini", "total"),
    ("今月の支出の合計を見せて", "total"),
    ("show me what's left this month", "left"),
)


@pytest.mark.parametrize("question", ASKS_FOR_ENTRIES)
def test_a_question_asking_for_the_entries_goes_to_the_agent(question: str) -> None:
    assert read_plain(question, Asked(TODAY)) is None


@pytest.mark.parametrize(("question", "shape"), KEPT_WITH_CODE)
def test_a_list_of_the_biggest_by_category_or_a_total_stays_with_code(
    question: str, shape: str
) -> None:
    read_as = read_plain(question, Asked(TODAY))
    assert read_as is not None
    assert read_as.shape == shape
