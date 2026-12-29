"""Shares of a total and averages by recipe (D155), through /v1/questions: the answer says
what is divided by what, no model runs, and every figure is tied to what was found."""

import uuid
from datetime import timedelta

from ...conftest import Databases
from ...support.ava_client import add_person
from ...support.recipe_people import ask, note, today_of


async def _person(databases: Databases, *entries: tuple[int, str, int, str]) -> uuid.UUID:
    """A made-up person with entries this month, each on its day of the month."""
    user_id = await add_person(databases.app)
    today = await today_of(databases, user_id)
    first = today.replace(day=1)
    days = [
        (min(first + timedelta(days=day - 1), today), name, amount, category)
        for day, name, amount, category in entries
    ]
    await note(databases, user_id, *days)
    return user_id


async def test_a_share_says_the_part_the_whole_and_the_percentage(databases: Databases) -> None:
    user_id = await _person(
        databases, (1, "Grab kantor", 30_000, "Transport"), (1, "Nasi padang", 70_000, "Makan")
    )

    answered = await ask(databases, user_id, "berapa persen pengeluaran buat transport bulan ini")

    assert answered.model_calls == []
    assert "Jadi Rp30.000 ÷ Rp100.000 = 30,0%." in answered.text
    assert answered.final["is_grounded"] is True


async def test_a_tiny_share_never_reads_zero(databases: Databases) -> None:
    user_id = await _person(
        databases, (1, "Parkir", 500, "Transport"), (1, "Sewa kos", 2_000_000, "Rumah")
    )

    answered = await ask(databases, user_id, "what share of my spending was transport this month")

    assert answered.model_calls == []
    assert "Rp500 ÷ Rp2.000.500 = <0.1%." in answered.text


async def test_nearly_all_never_reads_a_hundred(databases: Databases) -> None:
    user_id = await _person(
        databases, (1, "Parkir", 500, "Transport"), (1, "Sewa kos", 2_000_000, "Rumah")
    )

    answered = await ask(databases, user_id, "berapa persen kos bulan ini")

    assert answered.model_calls == []
    assert "Rp2.000.000 ÷ Rp2.000.500 = >99,9%." in answered.text


async def test_an_average_per_day_divides_by_the_days_of_the_period(
    databases: Databases,
) -> None:
    user_id = await add_person(databases.app)
    last_day = (await today_of(databases, user_id)).replace(day=1) - timedelta(days=1)
    await note(databases, user_id, (last_day, "Nasi padang", 100_000, "Makan"))
    days = last_day.day
    average = (2 * 100_000 + days) // (2 * days)

    answered = await ask(databases, user_id, "rata2 pengeluaran per hari bulan lalu")

    assert answered.model_calls == []
    shown = f"Rp100.000 ÷ {days} hari = rata-rata Rp{average:,} per hari".replace(",", ".")
    assert shown in answered.text
    assert answered.final["is_grounded"] is True


async def test_an_average_per_week_is_the_days_average_times_seven(
    databases: Databases,
) -> None:
    user_id = await add_person(databases.app)
    last_day = (await today_of(databases, user_id)).replace(day=1) - timedelta(days=1)
    await note(databases, user_id, (last_day, "Nasi padang", 100_000, "Makan"))
    days = last_day.day
    average = (2 * 100_000 * 7 + days) // (2 * days)

    answered = await ask(databases, user_id, "average spending per week last month")

    assert answered.model_calls == []
    weekly = f"Rp{average:,}".replace(",", ".")
    shown = f"Rp100.000 ÷ {days} days, times 7 = {weekly} a week"
    assert shown in answered.text
    assert answered.final["is_grounded"] is True


async def test_an_average_with_no_period_named_goes_to_the_ai(databases: Databases) -> None:
    user_id = await _person(databases, (1, "Bensin", 50_000, "Transport"))

    answered = await ask(databases, user_id, "rata2 bensin per minggu")

    assert answered.model_calls != []
