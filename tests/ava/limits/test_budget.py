"""The monthly model budget, spent as a daily slice (src/ava/limits/budget.py, D65): each day may
spend what's left of the month over the days left, today included, in WIB."""

import uuid
from datetime import UTC, date, datetime, timedelta

import pytest

from ava.content.tables import model_spend
from ava.limits.budget import (
    add_spend,
    budget_today,
    ensure_budget,
    ensure_fair_share,
    spend_day,
    spent_this_month,
)
from ava.metadata.tables import requests, steps
from ava.metadata.vocabulary import RefusalReason
from ava.request.gates import RefusedError

from ...conftest import Databases
from ...support.ava_client import add_person

BUDGET_USD = 10.0
DOLLAR = 1_000_000  # micro-dollars
# 2027-01-01 10:00 WIB; January has 31 days.
NEW_YEARS_DAY = datetime(2027, 1, 1, 3, tzinfo=UTC)


async def _spend(databases: Databases, day: date, microusd: int) -> None:
    async with databases.app.begin() as connection:
        await connection.execute(model_spend.insert().values(day=day, spent_microusd=microusd))


async def _today(databases: Databases, now: datetime) -> tuple[int, bool]:
    async with databases.app.connect() as connection:
        today = await budget_today(connection, BUDGET_USD, now)
    return today.slice, today.is_used_up


def test_a_spend_late_in_the_utc_evening_is_the_next_wib_day() -> None:
    assert spend_day(datetime(2026, 12, 31, 18, 30, tzinfo=UTC)) == date(2027, 1, 1)


async def test_the_first_day_s_slice_is_the_budget_over_the_month_s_days(
    databases: Databases,
) -> None:
    assert await _today(databases, NEW_YEARS_DAY) == (10 * DOLLAR // 31, False)


async def test_last_month_s_spending_doesn_t_count(databases: Databases) -> None:
    await _spend(databases, date(2026, 12, 31), 10 * DOLLAR)
    assert await _today(databases, NEW_YEARS_DAY) == (10 * DOLLAR // 31, False)
    async with databases.app.connect() as connection:
        assert await spent_this_month(connection, NEW_YEARS_DAY) == 0


async def test_a_used_slice_refuses_until_the_next_day(databases: Databases) -> None:
    await _spend(databases, date(2027, 1, 1), DOLLAR)  # over the day's ~$0.32
    async with databases.app.connect() as connection:
        with pytest.raises(RefusedError) as refused:
            await ensure_budget(connection, BUDGET_USD, NEW_YEARS_DAY)
        assert refused.value.reason == RefusalReason.BUDGET_EXHAUSTED
        await ensure_budget(connection, BUDGET_USD, datetime(2027, 1, 2, 3, tzinfo=UTC))


async def test_after_a_heavy_day_the_rest_of_the_month_shares_what_s_left(
    databases: Databases,
) -> None:
    await _spend(databases, date(2027, 1, 1), 4 * DOLLAR)
    second_day = datetime(2027, 1, 2, 3, tzinfo=UTC)
    assert await _today(databases, second_day) == (6 * DOLLAR // 30, False)


async def test_the_last_day_may_spend_all_that_s_left(databases: Databases) -> None:
    await _spend(databases, date(2027, 1, 10), 7 * DOLLAR)
    last_day = datetime(2027, 1, 31, 3, tzinfo=UTC)
    assert await _today(databases, last_day) == (3 * DOLLAR, False)


async def test_an_overspent_month_leaves_nothing_for_today(databases: Databases) -> None:
    await _spend(databases, date(2027, 1, 1), 11 * DOLLAR)
    assert await _today(databases, datetime(2027, 1, 5, 3, tzinfo=UTC)) == (0, True)


async def test_spend_is_kept_on_its_wib_day(databases: Databases) -> None:
    late_evening_utc = datetime(2026, 12, 31, 18, 30, tzinfo=UTC)  # 01:30 on Jan 1, WIB
    async with databases.app.begin() as connection:
        await add_spend(connection, late_evening_utc, 5)
    async with databases.app.connect() as connection:
        assert await spent_this_month(connection, NEW_YEARS_DAY) == 5


async def _spent_by(databases: Databases, user_id: uuid.UUID, at: datetime, microusd: int) -> None:
    """One answered question of theirs that cost `microusd`, as recorded."""
    request_id = uuid.uuid4()
    async with databases.owner.begin() as connection:
        await connection.execute(
            requests.insert().values(
                request_id=request_id,
                user_id=user_id,
                kind="ask",
                status="succeeded",
                started_at=at,
                schema_version=1,
                updated_at=at,
            )
        )
        await connection.execute(
            steps.insert().values(
                step_id=uuid.uuid4(), request_id=request_id, attempt=1, step_kind="generate",
                status="succeeded", latency_ms=1, input_tokens=1, output_tokens=1,
                estimated_cost_microusd=microusd, started_at=at, schema_version=1, updated_at=at,
            )
        )  # fmt: skip


async def test_one_person_past_a_quarter_of_today_s_slice_is_stopped_for_today(
    databases: Databases,
) -> None:
    heavy, someone_else = await add_person(databases.app), await add_person(databases.app)
    slice_today = 10 * DOLLAR // 31
    await _spent_by(databases, heavy, NEW_YEARS_DAY, slice_today // 4 + 1)
    async with databases.owner.connect() as connection:
        with pytest.raises(RefusedError) as refused:
            await ensure_fair_share(connection, BUDGET_USD, heavy, NEW_YEARS_DAY)
        assert refused.value.reason == RefusalReason.DAILY_LIMIT
        await ensure_fair_share(connection, BUDGET_USD, someone_else, NEW_YEARS_DAY)
        tomorrow = NEW_YEARS_DAY + timedelta(days=1)
        await ensure_fair_share(connection, BUDGET_USD, heavy, tomorrow)
