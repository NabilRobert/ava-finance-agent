"""Comparing two periods by recipe (D155), through /v1/questions: both totals, the
difference in words, no model, and the answer tied to what the search found. Entries sit on
the first day of each month, so the same-days cut never leaves one out."""

import uuid
from datetime import date, timedelta

import pytest

from ...conftest import Databases
from ...support.ava_client import add_person
from ...support.recipe_people import ask, note, pin_clock, today_of


async def _person_with_two_months(databases: Databases) -> tuple[uuid.UUID, date]:
    user_id = await add_person(databases.app)
    today = await today_of(databases, user_id)
    this_month = today.replace(day=1)
    last_month = (this_month - timedelta(days=1)).replace(day=1)
    await note(
        databases, user_id,
        (this_month, "Kopi susu", 25_000, "Makan"),
        (this_month, "Kopi Kenangan", 30_000, "Makan"),
        (last_month, "Kopi tubruk", 12_000, "Makan"),
        (last_month, "Bensin pertalite", 50_000, "Transport"),
    )  # fmt: skip
    return user_id, today


async def test_two_months_of_a_name_are_compared_with_the_difference_in_words(
    databases: Databases,
) -> None:
    user_id, _ = await _person_with_two_months(databases)

    answered = await ask(databases, user_id, "kopi bulan ini vs bulan lalu")

    assert answered.model_calls == []
    assert 'pengeluaran untuk "kopi": Rp55.000.' in answered.text
    assert ": Rp12.000. Jadi " in answered.text
    assert ": Rp43.000 lebih banyak." in answered.text
    assert answered.final["is_grounded"] is True


async def test_a_comparative_before_its_name_still_compares(databases: Databases) -> None:
    user_id, _ = await _person_with_two_months(databases)

    answered = await ask(databases, user_id, "lebih banyak kopi bulan ini dibanding bulan lalu")

    assert answered.model_calls == []
    assert ": Rp43.000 lebih banyak." in answered.text


async def test_a_comparison_with_nothing_noted_on_one_side_gives_no_difference(
    databases: Databases,
) -> None:
    user_id, _ = await _person_with_two_months(databases)

    answered = await ask(databases, user_id, "petrol last month compared to this month")

    assert answered.model_calls == []
    assert "Rp50.000" in answered.text and ": nothing noted." in answered.text
    assert "nothing to compare" in answered.text  # with the dates unless on a month's last day
    assert "more" not in answered.text
    assert answered.final["is_grounded"] is True


async def test_periods_of_different_units_go_to_the_ai(databases: Databases) -> None:
    user_id, _ = await _person_with_two_months(databases)

    answered = await ask(databases, user_id, "kopi bulan ini vs minggu lalu")

    assert answered.model_calls != []


async def test_lebih_boros_with_no_subject_compares_all_spending(databases: Databases) -> None:
    user_id, _ = await _person_with_two_months(databases)

    answered = await ask(databases, user_id, "bulan ini lebih boros dari bulan lalu ga")

    assert answered.model_calls == []
    assert "Rp55.000" in answered.text and "Rp62.000" in answered.text
    assert "Rp7.000 lebih sedikit." in answered.text
    assert "boros" not in answered.text.lower()  # where the money went, never a judgement
    assert answered.final["is_grounded"] is True


async def test_one_period_after_naik_is_compared_with_this_one(databases: Databases) -> None:
    user_id, _ = await _person_with_two_months(databases)

    answered = await ask(databases, user_id, "kopi naik ga dari bulan lalu")

    assert answered.model_calls == []
    assert ": Rp43.000 lebih banyak." in answered.text


@pytest.mark.parametrize(
    "question",
    ["kopi sm bensin bulan ini dibanding bulan lalu", "coffee and fuel this month vs last month"],
)
async def test_a_comparison_of_two_subjects_goes_to_the_ai(
    databases: Databases, question: str
) -> None:
    user_id, _ = await _person_with_two_months(databases)

    answered = await ask(databases, user_id, question)

    assert answered.model_calls != []  # one joined total compares neither of them


async def test_a_plain_total_of_two_subjects_is_still_answered(databases: Databases) -> None:
    user_id, _ = await _person_with_two_months(databases)

    answered = await ask(databases, user_id, "kopi sm bensin bulan lalu")

    assert answered.model_calls == []
    assert "Rp62.000" in answered.text


@pytest.mark.parametrize(
    "question",
    [
        "kopi bulan ini naik ga",
        "kopi bln ini banyakan apa bln kemaren",
        "did coffee go up this month",
    ],
)
async def test_a_casual_comparison_of_one_name_is_answered_by_code(
    databases: Databases, question: str
) -> None:
    user_id, _ = await _person_with_two_months(databases)

    answered = await ask(databases, user_id, question)

    assert answered.model_calls == []
    assert "Rp43.000" in answered.text
    assert answered.final["is_grounded"] is True


async def test_a_name_with_an_ending_is_read_as_the_name_noted(databases: Databases) -> None:
    user_id, _ = await _person_with_two_months(databases)

    answered = await ask(databases, user_id, "kopinya bulan ini vs bulan lalu")

    assert answered.model_calls == []
    assert ": Rp43.000 lebih banyak." in answered.text
    assert "kopinya" in answered.text  # the answer says how it read the word


async def test_an_ending_on_a_word_never_noted_goes_to_the_ai(databases: Databases) -> None:
    user_id, _ = await _person_with_two_months(databases)

    answered = await ask(databases, user_id, "tehnya bulan ini vs bulan lalu")

    assert answered.model_calls != []


async def test_naik_before_a_name_is_riding_and_goes_to_the_ai(databases: Databases) -> None:
    user_id, today = await _person_with_two_months(databases)
    last_month = (today.replace(day=1) - timedelta(days=1)).replace(day=1)
    await note(
        databases, user_id,
        (today.replace(day=1), "Grab ke kantor", 40_000, "Transport"),
        (last_month, "Grab", 90_000, "Transport"),
    )  # fmt: skip

    answered = await ask(databases, user_id, "naik grab bulan ini")

    assert answered.model_calls != []  # "naik grab" is riding Grab, not a rise


async def test_naik_between_two_names_is_riding_and_goes_to_the_ai(databases: Databases) -> None:
    user_id, today = await _person_with_two_months(databases)
    await note(databases, user_id, (today.replace(day=1), "Tiket bus", 20_000, "Transport"))

    answered = await ask(databases, user_id, "tiket naik bus bulan ini berapa")

    assert answered.model_calls != []  # never "tiket bus" compared with last month


async def test_up_inside_a_name_is_no_rise_and_goes_to_the_ai(databases: Databases) -> None:
    user_id, today = await _person_with_two_months(databases)
    last_month = (today.replace(day=1) - timedelta(days=1)).replace(day=1)
    await note(
        databases, user_id,
        (today.replace(day=1), "Make up Wardah", 300_000, "Belanja"),
        (last_month, "Make up Wardah", 100_000, "Belanja"),
    )  # fmt: skip

    answered = await ask(databases, user_id, "make up bulan ini")

    assert answered.model_calls != []  # never the name "make" compared with last month


async def test_a_running_week_is_compared_with_the_same_days_of_last_week(
    databases: Databases, monkeypatch: pytest.MonkeyPatch
) -> None:
    pin_clock(monkeypatch, date(2026, 12, 29))  # a Tuesday: the week began on the 28th
    user_id = await add_person(databases.app)
    await note(
        databases, user_id,
        (date(2026, 12, 28), "Kopi susu", 20_000, "Makan"),
        (date(2026, 12, 21), "Kopi susu", 30_000, "Makan"),
        (date(2026, 12, 25), "Kopi susu", 100_000, "Makan"),  # a Friday: not yet this week
    )  # fmt: skip

    answered = await ask(databases, user_id, "kopi minggu ini vs minggu lalu")

    assert answered.model_calls == []
    assert ": Rp10.000 lebih sedikit." in answered.text  # not Rp110.000 against all the week
    assert "hari yang sama" in answered.text


async def test_nothing_on_the_same_days_last_month_names_those_dates(
    databases: Databases, monkeypatch: pytest.MonkeyPatch
) -> None:
    pin_clock(monkeypatch, date(2026, 12, 14))
    user_id = await add_person(databases.app)
    await note(
        databases, user_id,
        (date(2026, 12, 3), "Kopi susu", 20_000, "Makan"),
        (date(2026, 11, 20), "Kopi susu", 30_000, "Makan"),  # after the same days
    )  # fmt: skip

    answered = await ask(databases, user_id, "kopi bulan ini vs bulan lalu")

    assert answered.model_calls == []
    assert answered.text.startswith(
        '1\u201314 Desember 2026, pengeluaran untuk "kopi": Rp20.000. '
        "1\u201314 November 2026 (hari yang sama): belum ada yang dicatat. "
        "Pada 1\u201314 November 2026 belum ada yang dicatat, jadi belum ada pembanding untuk "
        "tanggal yang sama."
    )
