"""Wawasan's highlights for a range: counts and entries with no category, the biggest
entries, and money per weekday (src/ava/entries/highlights.py, GET /v1/entries/highlights)."""

import uuid
from dataclasses import dataclass
from datetime import date

import httpx

from ava.content.tables import ledger_entries
from tests.ava_client import CALLER_KEY, add_person, ava_client
from tests.conftest import Databases

CALLER = {"X-Caller-Key": CALLER_KEY}
NOVEMBER = {"date_from": "2026-11-01", "date_to": "2026-11-30"}


@dataclass(frozen=True)
class Made:
    on: date
    amount: int
    category: str | None = "Makan"
    direction: str = "spending"
    currency: str = "IDR"


async def _add(databases: Databases, user_id: uuid.UUID, made: Made) -> None:
    async with databases.owner.begin() as connection:
        await connection.execute(
            ledger_entries.insert().values(
                entry_id=uuid.uuid4(),
                user_id=user_id,
                transaction_name=f"entry {made.amount}",
                amount_minor=made.amount,
                currency=made.currency,
                occurred_on=made.on,
                direction=made.direction,
                category=made.category,
            )
        )


async def _highlights(databases: Databases, user_id: uuid.UUID, **params: str) -> httpx.Response:
    async with ava_client(databases.app) as client:
        response = await client.get(
            "/v1/entries/highlights", params={"user_id": str(user_id), **params}, headers=CALLER
        )
    return response


async def test_entries_and_those_without_a_category_are_counted(databases: Databases) -> None:
    me = await add_person(databases.app)
    await _add(databases, me, Made(date(2026, 11, 2), 10_000))
    await _add(databases, me, Made(date(2026, 11, 3), 20_000, category=None))
    await _add(databases, me, Made(date(2026, 11, 4), 900, currency="JPY", category=None))
    await _add(databases, me, Made(date(2026, 10, 31), 5_000, category=None))  # before the range
    counts = (await _highlights(databases, me, **NOVEMBER)).json()["counts"]
    by_currency = {row["currency"]: (row["entries"], row["uncategorised"]) for row in counts}
    assert by_currency == {"IDR": (2, 1), "JPY": (1, 1)}


async def test_the_five_biggest_come_largest_first_per_direction(databases: Databases) -> None:
    me = await add_person(databases.app)
    for amount in (1_000, 7_000, 3_000, 9_000, 5_000, 2_000):
        await _add(databases, me, Made(date(2026, 11, 10), amount))
    await _add(databases, me, Made(date(2026, 11, 25), 4_000_000, "Gaji", "income"))
    biggest = (await _highlights(databases, me, **NOVEMBER)).json()["biggest"]
    spending = [row["amount_minor"] for row in biggest if row["direction"] == "spending"]
    assert spending == [9_000, 7_000, 5_000, 3_000, 2_000]  # 1,000 is the sixth
    assert [row["amount_minor"] for row in biggest if row["direction"] == "income"] == [4_000_000]
    assert biggest[0]["occurred_on"] == "2026-11-25"  # shaped like a listed entry


async def test_money_is_summed_per_weekday_monday_first(databases: Databases) -> None:
    me = await add_person(databases.app)
    await _add(databases, me, Made(date(2026, 11, 2), 10_000))  # a Monday
    await _add(databases, me, Made(date(2026, 11, 9), 5_000))  # the next Monday
    await _add(databases, me, Made(date(2026, 11, 8), 3_000))  # a Sunday
    weekdays = (await _highlights(databases, me, **NOVEMBER)).json()["weekdays"]
    assert [(row["weekday"], row["total_minor"]) for row in weekdays] == [(1, 15_000), (7, 3_000)]


async def test_someone_elses_entries_never_count(databases: Databases) -> None:
    me = await add_person(databases.app)
    someone = await add_person(databases.app)
    await _add(databases, someone, Made(date(2026, 11, 2), 10_000))
    body = (await _highlights(databases, me, **NOVEMBER)).json()
    assert body == {"counts": [], "biggest": [], "weekdays": []}


async def test_a_backwards_range_is_refused_with_what_to_do(databases: Databases) -> None:
    me = await add_person(databases.app)
    response = await _highlights(databases, me, date_from="2026-11-30", date_to="2026-11-01")
    assert response.status_code == 422
    assert "swap them" in response.text


async def test_a_day_stored_as_minus_infinity_leaves_the_weekdays_working(
    databases: Databases,
) -> None:
    """asyncpg stores 0001-01-01 as -infinity, which has no weekday: one saved before entry
    days were bounded mustn't break every "all time" view after it."""
    me = await add_person(databases.app)
    await _add(databases, me, Made(date.min, 1_000))
    await _add(databases, me, Made(date(2026, 11, 2), 10_000))  # a Monday
    response = await _highlights(databases, me, date_from="0001-01-01", date_to="2026-11-30")
    weekdays = response.json()["weekdays"]
    assert [(row["weekday"], row["total_minor"]) for row in weekdays] == [(1, 10_000)]
