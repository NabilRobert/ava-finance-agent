"""D125: code writes the answer, saying how it read the question, currencies apart."""

from datetime import date

from ava.ask.answer_tables import TABLE_MARKER
from ava.ask.plain_periods import Period
from ava.ask.plain_reader import PlainQuestion
from ava.ask.plain_replies import Found, period_text, write_answer
from ava.metadata.vocabulary import EntryDirection

DECEMBER = Period(date(2026, 12, 1), date(2026, 12, 27))
SPENDING, INCOME = EntryDirection.SPENDING, EntryDirection.INCOME
# The search keys its totals by the direction's text, as the database gives it.
SPENT, EARNED = str(SPENDING), str(INCOME)
A_ROW: dict[str, object] = {"entry_id": "x", "amount_minor": 50_000}


def found(
    totals: dict[str, dict[str, int]],
    count: int = 4,
    left: dict[str, int] | None = None,  # None: no currency has income noted
    no_income: tuple[str, ...] = (),
) -> Found:
    rows = [A_ROW] if count else []
    return Found(totals, {}, count, rows, left or {}, no_income)


def test_the_period_is_written_out_in_each_language() -> None:
    assert period_text(DECEMBER, "id") == "1\u201327 Desember 2026"
    assert period_text(DECEMBER, "en") == "1\u201327 December 2026"
    assert period_text(DECEMBER, "ja") == "2026年12月1日〜27日"


def test_a_single_day_is_written_once() -> None:
    day = Period(date(2026, 12, 26), date(2026, 12, 26))
    assert period_text(day, "en") == "26 December 2026"
    assert period_text(day, "ja") == "2026年12月26日"


def test_a_period_across_years_names_both() -> None:
    across = Period(date(2025, 12, 29), date(2026, 1, 4))
    assert period_text(across, "en") == "29 December 2025 \u2013 4 January 2026"


def test_the_total_says_how_it_read_the_question_and_lists_examples() -> None:
    question = PlainQuestion("total", DECEMBER, SPENDING)
    answer = write_answer(question, found({SPENT: {"IDR": 1_250_000}}), "id")
    assert answer.startswith("Pengeluaran 1\u201327 Desember 2026: Rp1.250.000, dari 4 catatan.")
    assert answer.endswith(TABLE_MARKER)


def test_rupiah_and_yen_are_never_added_together() -> None:
    question = PlainQuestion("total", DECEMBER, SPENDING)
    answer = write_answer(question, found({SPENT: {"JPY": 3000, "IDR": 50_000}}), "en")
    assert "Rp50.000 and ¥3,000" in answer


def test_nothing_noted_gets_its_own_honest_sentence() -> None:
    question = PlainQuestion("total", DECEMBER, INCOME)
    answer = write_answer(question, found({}, count=0), "en")
    assert answer == "No income is noted for 1\u201327 December 2026."


def test_a_category_with_no_side_named_takes_its_entries_side() -> None:
    question = PlainQuestion("category", DECEMBER, None, "Gaji")
    answer = write_answer(question, found({EARNED: {"IDR": 9_000_000}}), "en")
    assert answer.startswith("Income from Gaji, 1\u201327 December 2026: Rp9.000.000")


def test_an_empty_category_says_nothing_is_noted_under_it() -> None:
    question = PlainQuestion("category", DECEMBER, None, "Hiburan")
    assert "Hiburan" in write_answer(question, found({}, count=0), "id")


def test_every_category_is_listed_with_its_total() -> None:
    question = PlainQuestion("categories", DECEMBER, SPENDING)
    totals = {SPENT: {"IDR": {"Makan": 300_000, "Transport": 100_000}}}
    answer = write_answer(question, Found({SPENT: {"IDR": 400_000}}, totals, 6, [A_ROW]), "en")
    assert "- Makan: Rp300.000\n- Transport: Rp100.000" in answer


def test_the_biggest_heading_says_how_many() -> None:
    question = PlainQuestion("biggest", DECEMBER, SPENDING, None, 3)
    answer = write_answer(question, found({SPENT: {"IDR": 1}}), "en")
    assert answer == f"3 biggest expenses, 1\u201327 December 2026:\n{TABLE_MARKER}"


def test_left_says_it_is_not_a_bank_balance() -> None:
    totals = {EARNED: {"IDR": 5_000_000}, SPENT: {"IDR": 3_000_000}}
    answer = write_answer(
        PlainQuestion("left", DECEMBER), found(totals, left={"IDR": 2_000_000}), "en"
    )
    assert "Rp2.000.000" in answer
    assert "not a bank balance" in answer


def test_left_below_zero_says_how_much_short() -> None:
    totals = {EARNED: {"IDR": 1_000_000}, SPENT: {"IDR": 3_000_000}}
    answer = write_answer(
        PlainQuestion("left", DECEMBER), found(totals, left={"IDR": -2_000_000}), "id"
    )
    assert "kurang Rp2.000.000" in answer


def test_left_with_no_income_says_it_cannot_be_worked_out() -> None:
    totals = {SPENT: {"JPY": 4000}}
    answer = write_answer(PlainQuestion("left", DECEMBER), found(totals, no_income=("JPY",)), "en")
    assert answer.startswith("No JPY income is noted")
    assert "¥4,000" in answer


def test_one_entry_is_said_as_one_in_english() -> None:
    total = PlainQuestion("total", DECEMBER, SPENDING)
    category = PlainQuestion("category", DECEMBER, SPENDING, "Makan")

    total_answer = write_answer(total, found({SPENT: {"IDR": 50_000}}, count=1), "en")
    category_answer = write_answer(category, found({SPENT: {"IDR": 50_000}}, count=1), "en")

    assert "Rp50.000, from 1 entry." in total_answer
    assert "Rp50.000, from 1 entry." in category_answer


def test_many_entries_keep_each_language_s_own_words() -> None:
    question = PlainQuestion("total", DECEMBER, SPENDING)

    assert "from 2 entries." in write_answer(question, found({SPENT: {"IDR": 1}}, count=2), "en")
    assert "dari 1 catatan." in write_answer(question, found({SPENT: {"IDR": 1}}, count=1), "id")
    assert "（1件の記録から）" in write_answer(question, found({SPENT: {"IDR": 1}}, count=1), "ja")
