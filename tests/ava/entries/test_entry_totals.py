"""Wawasan's range filters: money per day, month or year over any range, per category,
and where "all time" starts (src/ava/entries/totals.py, src/ava/api/entry_totals.py)."""

import uuid
from datetime import date

import httpx

from ava.content.tables import ledger_entries

from ...conftest import Databases
from ...support.ava_client import CALLER_KEY, add_person, ava_client

CALLER = {"X-Caller-Key": CALLER_KEY}


async def _add(
    databases: Databases, user_id: uuid.UUID, on: date, amount: int, category: str | None
) -> None:
    async with databases.owner.begin() as connection:
        await connection.execute(
            ledger_entries.insert().values(
                entry_id=uuid.uuid4(),
                user_id=user_id,
                transaction_name=f"entry {amount}",
                amount_minor=amount,
                currency="IDR",
                occurred_on=on,
                direction="spending",
                category=category,
            )
        )


async def _totals(databases: Databases, user_id: uuid.UUID, **params: str) -> httpx.Response:
    async with ava_client(databases.app) as client:
        response = await client.get(
            "/v1/entries/totals", params={"user_id": str(user_id), **params}, headers=CALLER
        )
    return response


async def _three_entries(databases: Databases) -> uuid.UUID:
    me = await add_person(databases.app)
    await _add(databases, me, date(2026, 10, 30), 10_000, "Makan")
    await _add(databases, me, date(2026, 11, 2), 20_000, "Makan")
    await _add(databases, me, date(2026, 11, 2), 5_000, "Transport")
    await _add(databases, me, date(2026, 12, 1), 7_000, "Belanja")
    return me


async def test_a_range_across_months_sums_each_day(databases: Databases) -> None:
    me = await _three_entries(databases)
    response = await _totals(
        databases, me, date_from="2026-10-30", date_to="2026-11-02", grain="day"
    )
    periods = [(row["period"], row["total_minor"]) for row in response.json()["periods"]]
    assert periods == [("2026-10-30", 10_000), ("2026-11-02", 25_000)]


async def test_a_range_of_months_sums_each_month_and_category(databases: Databases) -> None:
    me = await _three_entries(databases)
    response = await _totals(databases, me, date_from="2026-11-01", date_to="2026-11-30")
    body = response.json()
    assert [(row["period"], row["total_minor"]) for row in body["periods"]] == [("2026-11", 25_000)]
    by_category = {row["category"]: row["total_minor"] for row in body["categories"]}
    assert by_category == {"Makan": 20_000, "Transport": 5_000}  # October's and December's stay out


async def test_entries_with_no_category_are_totalled_as_lainnya(databases: Databases) -> None:
    """As the pages show them, so a page and Ask name the same biggest category."""
    me = await add_person(databases.app)
    await _add(databases, me, date(2026, 12, 1), 4_000, None)
    await _add(databases, me, date(2026, 12, 2), 3_000, "Lainnya")
    body = (await _totals(databases, me, date_from="2026-12-01", date_to="2026-12-31")).json()
    by_category = {row["category"]: row["total_minor"] for row in body["categories"]}
    assert by_category == {"Lainnya": 7_000}


async def test_years_and_the_first_entrys_day(databases: Databases) -> None:
    me = await _three_entries(databases)
    response = await _totals(
        databases, me, date_from="2020-01-01", date_to="2026-12-31", grain="year"
    )
    body = response.json()
    assert [(row["period"], row["total_minor"]) for row in body["periods"]] == [("2026", 42_000)]
    assert body["first_day"] == "2026-10-30"


async def test_a_backwards_range_is_refused_with_what_to_do(databases: Databases) -> None:
    me = await add_person(databases.app)
    response = await _totals(databases, me, date_from="2026-11-30", date_to="2026-11-01")
    assert response.status_code == 422
    assert "swap them" in response.text


async def test_more_than_a_year_of_days_asks_for_months(databases: Databases) -> None:
    me = await add_person(databases.app)
    response = await _totals(
        databases, me, date_from="2025-01-01", date_to="2026-06-30", grain="day"
    )
    assert response.status_code == 422
    assert "pick month or year" in response.text
