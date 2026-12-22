"""The Assets page's history line on Yosan's API (AS13, slice A3): one point at each month
end since the first holding was added, plus today, answered quickly for 100 holdings."""

import calendar
import time
import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncEngine

from ava.content.asset_tables import holding_amounts, holdings
from ava.holdings.drafts import MAX_HOLDINGS
from tests.conftest import Databases
from tests.support.ava_client import ava_client, headers
from tests.support.holding_api import person_with_assets
from tests.support.holding_fixtures import add_gold, add_price

HISTORY_BUDGET_SECONDS = 2.0  # the slice's bar: p95 under 2 s with 100 holdings (A3)
TIMED_RUNS = 5
MONTHS_OF_AMOUNTS = 24  # two years of a new amount each month, on every holding
MID_MONTH = 15  # starting mid-month keeps month-ends away from the first day


def _month_end(day: date) -> date:
    return day.replace(day=calendar.monthrange(day.year, day.month)[1])


async def test_the_history_has_each_month_end_since_the_first_holding_and_today(
    databases: Databases,
) -> None:
    today = datetime.now(UTC).date()
    two_months_back = (today.replace(day=1) - timedelta(days=40)).replace(day=15)
    one_month_back = _month_end(two_months_back) + timedelta(days=1)
    async with databases.app.begin() as connection:
        price_day = datetime.combine(two_months_back, datetime.min.time(), UTC)
        await add_price(connection, "XAU", "IDR", Decimal("1000000"), price_day)
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        async with databases.owner.begin() as connection:
            await add_gold(connection, user_id, 2_000, on=two_months_back)
        history = (
            await client.get(f"/v1/people/{user_id}/worth/history", headers=headers())
        ).json()
    days = [point["day"] for point in history["points"]]
    expected = [_month_end(two_months_back), _month_end(one_month_back), today]
    assert days == [str(day) for day in expected]
    assert {point["net"] for point in history["points"]} == {2_000_000}
    assert history["home_currency"] == "IDR"


def _holding_rows(user_id: uuid.UUID, first: date) -> list[dict[str, object]]:
    now = datetime.now(UTC)
    rows: list[dict[str, object]] = []
    for number in range(MAX_HOLDINGS):
        is_gold = number % 2 == 0  # half priced, half typed with a yearly rate to compound
        rows.append(
            {
                "holding_id": uuid.uuid4(),
                "user_id": user_id,
                "side": "owned",
                "kind": "gold" if is_gold else "property",
                "name": f"holding {number}",
                "unit": "XAU" if is_gold else "IDR",
                "yearly_rate_bps": None if is_gold else 800,
                "added_on": first,
                "created_at": now,
            }
        )
    return rows


def _amount_rows(holding_rows: list[dict[str, object]], first: date) -> list[dict[str, object]]:
    now = datetime.now(UTC)
    return [
        {
            "amount_id": uuid.uuid4(),
            "holding_id": holding["holding_id"],
            "user_id": holding["user_id"],
            "on_day": first + timedelta(days=30 * month),
            "amount_minor": 1_000 + month,
            "request_id": uuid.uuid4(),
            "created_at": now,
        }
        for holding in holding_rows
        for month in range(MONTHS_OF_AMOUNTS)
    ]


async def _fill(owner: AsyncEngine, user_id: uuid.UUID, first: date) -> None:
    holding_rows = _holding_rows(user_id, first)
    async with owner.begin() as connection:
        await connection.execute(holdings.insert(), holding_rows)
        await connection.execute(holding_amounts.insert(), _amount_rows(holding_rows, first))
        for month in range(MONTHS_OF_AMOUNTS + 1):
            at = datetime.combine(first, datetime.min.time(), UTC) + timedelta(days=30 * month)
            await add_price(connection, "XAU", "IDR", Decimal("1500000") + month, at)


def _mid_month_back(months: int) -> date:
    """The 15th, `months` whole months ago. Counting back in days made the number of
    month-ends since then depend on today's date, so the test failed on some days."""
    today = datetime.now(UTC).date()
    year, month_index = divmod(today.year * 12 + today.month - 1 - months, 12)
    return date(year, month_index + 1, MID_MONTH)


async def test_the_history_of_100_holdings_answers_within_two_seconds(
    databases: Databases,
) -> None:
    first = _mid_month_back(MONTHS_OF_AMOUNTS)
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        await _fill(databases.owner, user_id, first)
        path = f"/v1/people/{user_id}/worth/history"
        timings: list[float] = []
        answered = await client.get(path, headers=headers())  # once to warm up, untimed
        for _ in range(TIMED_RUNS):
            started = time.perf_counter()
            answered = await client.get(path, headers=headers())
            timings.append(time.perf_counter() - started)
    print(f"history of 100 holdings: slowest of {TIMED_RUNS} runs {max(timings):.3f} s")
    today = answered.json()["points"][-1]
    # One point per month-end since `first`, plus today's.
    assert len(answered.json()["points"]) == MONTHS_OF_AMOUNTS + 1
    assert (today["excluded"], today["net"] > 0) == (0, True)  # every holding was valued
    assert max(timings) < HISTORY_BUDGET_SECONDS
