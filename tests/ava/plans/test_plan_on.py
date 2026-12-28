"""Which plan a person is on (src/ava/plans/plan_on.py, D129): none before plans start,
Pribadi while paid or in the free month and for 3 days after, Gratis otherwise, all in the
person's own days."""

import uuid
from datetime import UTC, date, datetime

import pytest

from ava.plans.catalog import PlanName
from ava.plans.plan_on import PlanToday, last_day_of_month_from, plan_on

from ...conftest import Databases
from ...support.plans import add_paid_period, person_who_joined

STARTS_ON = date(2027, 2, 1)
BEFORE_START = datetime(2027, 1, 10, tzinfo=UTC)
AFTER_START = datetime(2027, 3, 10, 5, tzinfo=UTC)  # 12:00 WIB, past the free month and grace


async def _plan(
    databases: Databases, user_id: uuid.UUID, now: datetime, starts_on: date | None = STARTS_ON
) -> PlanToday | None:
    async with databases.app.connect() as connection:
        return await plan_on(connection, user_id, now, starts_on)


async def test_no_one_is_on_a_plan_while_the_start_day_is_unset(databases: Databases) -> None:
    user_id = await person_who_joined(databases, AFTER_START)
    assert await _plan(databases, user_id, AFTER_START, None) is None


async def test_no_one_is_on_a_plan_before_the_start_day(databases: Databases) -> None:
    user_id = await person_who_joined(databases, BEFORE_START)
    await add_paid_period(databases, user_id, date(2027, 1, 1), date(2027, 1, 31))
    assert await _plan(databases, user_id, BEFORE_START) is None


async def test_the_start_day_is_the_persons_own_day(databases: Databases) -> None:
    # 1 February 00:30 in Jakarta is still 31 January in UTC.
    user_id = await person_who_joined(databases, AFTER_START)
    first_minutes = datetime(2027, 1, 31, 17, 30, tzinfo=UTC)
    found = await _plan(databases, user_id, first_minutes)
    assert found is not None and found.plan == PlanName.GRATIS


async def test_someone_who_joins_after_the_start_is_on_gratis(databases: Databases) -> None:
    user_id = await person_who_joined(databases, datetime(2027, 2, 5, tzinfo=UTC))
    found = await _plan(databases, user_id, datetime(2027, 2, 6, tzinfo=UTC))
    assert found is not None
    assert (found.plan, found.reason, found.ends_on) == (PlanName.GRATIS, "gratis", None)


async def test_someone_who_joined_before_gets_a_free_month_of_pribadi(databases: Databases) -> None:
    user_id = await person_who_joined(databases, BEFORE_START)
    found = await _plan(databases, user_id, datetime(2027, 2, 27, tzinfo=UTC))
    assert found is not None
    assert (found.plan, found.reason, found.ends_on) == (
        PlanName.PRIBADI,
        "free_month",
        date(2027, 2, 28),
    )


async def test_the_free_month_has_three_days_of_grace_then_gratis(databases: Databases) -> None:
    user_id = await person_who_joined(databases, BEFORE_START)
    in_grace = await _plan(databases, user_id, datetime(2027, 3, 3, 5, tzinfo=UTC))
    after = await _plan(databases, user_id, datetime(2027, 3, 4, 5, tzinfo=UTC))
    assert in_grace is not None and (in_grace.plan, in_grace.reason) == (PlanName.PRIBADI, "grace")
    assert after is not None and after.plan == PlanName.GRATIS


async def test_a_paid_period_puts_the_person_on_pribadi_until_its_last_day(
    databases: Databases,
) -> None:
    user_id = await person_who_joined(databases, datetime(2027, 2, 5, tzinfo=UTC))
    await add_paid_period(databases, user_id, date(2027, 3, 1), date(2027, 3, 31))
    found = await _plan(databases, user_id, AFTER_START)
    assert found is not None
    assert (found.plan, found.reason, found.ends_on) == (
        PlanName.PRIBADI,
        "paid",
        date(2027, 3, 31),
    )


async def test_a_period_paid_early_follows_on_to_its_own_end(databases: Databases) -> None:
    user_id = await person_who_joined(databases, datetime(2027, 2, 5, tzinfo=UTC))
    await add_paid_period(databases, user_id, date(2027, 3, 1), date(2027, 3, 31))
    await add_paid_period(databases, user_id, date(2027, 4, 1), date(2027, 4, 30))
    found = await _plan(databases, user_id, AFTER_START)
    assert found is not None and found.ends_on == date(2027, 4, 30)


async def test_a_period_paid_during_the_free_month_starts_after_it(databases: Databases) -> None:
    user_id = await person_who_joined(databases, BEFORE_START)
    await add_paid_period(databases, user_id, date(2027, 3, 1), date(2027, 3, 31))
    in_free = await _plan(databases, user_id, datetime(2027, 2, 10, tzinfo=UTC))
    after_free = await _plan(databases, user_id, AFTER_START)
    assert in_free is not None and (in_free.reason, in_free.ends_on) == (
        "free_month",
        date(2027, 3, 31),
    )
    assert after_free is not None and after_free.reason == "paid"


@pytest.mark.parametrize(
    ("now", "plan"),
    [
        (datetime(2027, 4, 3, 5, tzinfo=UTC), PlanName.PRIBADI),  # 3 April: the last grace day
        (datetime(2027, 4, 4, 5, tzinfo=UTC), PlanName.GRATIS),
    ],
)
async def test_a_paid_period_has_three_days_of_grace(
    databases: Databases, now: datetime, plan: PlanName
) -> None:
    user_id = await person_who_joined(databases, datetime(2027, 2, 5, tzinfo=UTC))
    await add_paid_period(databases, user_id, date(2027, 3, 1), date(2027, 3, 31))
    found = await _plan(databases, user_id, now)
    assert found is not None and found.plan == plan


async def test_a_period_ending_today_in_tokyo_has_not_ended_in_jakarta(
    databases: Databases,
) -> None:
    # 1 April 00:30 in Tokyo is 31 March 22:30 in Jakarta: still the period's last day there.
    late = datetime(2027, 3, 31, 15, 30, tzinfo=UTC)
    tokyo = await person_who_joined(databases, datetime(2027, 2, 5, tzinfo=UTC), "Asia/Tokyo")
    jakarta = await person_who_joined(databases, datetime(2027, 2, 5, tzinfo=UTC))
    for user_id in (tokyo, jakarta):
        await add_paid_period(databases, user_id, date(2027, 3, 1), date(2027, 3, 31))
    in_tokyo, in_jakarta = (
        await _plan(databases, tokyo, late),
        await _plan(databases, jakarta, late),
    )
    assert in_tokyo is not None and in_tokyo.reason == "grace"
    assert in_jakarta is not None and in_jakarta.reason == "paid"


@pytest.mark.parametrize(
    ("first_day", "last_day"),
    [
        (date(2027, 2, 1), date(2027, 2, 28)),
        (date(2027, 1, 31), date(2027, 2, 28)),
        (date(2027, 1, 15), date(2027, 2, 14)),
        (date(2027, 12, 1), date(2027, 12, 31)),
        (date(2027, 12, 31), date(2028, 1, 30)),
        (date(2028, 1, 31), date(2028, 2, 29)),  # a leap year
    ],
)
def test_a_month_from_a_day_ends_the_day_before_that_day_next_month(
    first_day: date, last_day: date
) -> None:
    assert last_day_of_month_from(first_day) == last_day
