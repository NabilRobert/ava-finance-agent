"""Which plan a person is on (src/ava/plans/plan_on.py, D129, D160): none before plans start;
Pribadi for a test user, while paid, or in the free month from one's first day, and for 3
extra days after; unpaid otherwise, with a proof waiting or not. All in the person's own days."""

import uuid
from datetime import UTC, date, datetime

import pytest
from sqlalchemy import update

from ava.content.payment_tables import payment_requests
from ava.content.tables import users
from ava.payments.vocabulary import RequestState
from ava.plans.catalog import PlanName
from ava.plans.plan_on import PaymentWaiting, PlanToday, last_day_of_month_from, plan_on

from ...conftest import Databases
from ...support.plans import add_paid_period, ask_for_a_renewal, person_who_joined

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
    user_id = await person_who_joined(databases, BEFORE_START)
    first_minutes = datetime(2027, 1, 31, 17, 30, tzinfo=UTC)
    found = await _plan(databases, user_id, first_minutes)
    assert found is not None and found.reason == "free_month"


async def test_someone_who_joins_after_the_start_gets_a_month_from_their_first_day(
    databases: Databases,
) -> None:
    user_id = await person_who_joined(databases, datetime(2027, 2, 5, tzinfo=UTC))
    found = await _plan(databases, user_id, datetime(2027, 2, 6, tzinfo=UTC))
    assert found is not None
    assert (found.plan, found.reason, found.ends_on) == (
        PlanName.PRIBADI,
        "free_month",
        date(2027, 3, 4),
    )


async def test_a_test_user_is_on_pribadi_with_no_end(databases: Databases) -> None:
    user_id = await person_who_joined(databases, BEFORE_START)
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users).where(users.c.user_id == user_id).values(is_test_user=True)
        )
    found = await _plan(databases, user_id, datetime(2027, 9, 1, tzinfo=UTC))
    assert found is not None
    assert (found.plan, found.reason, found.ends_on, found.unpaid) == (
        PlanName.PRIBADI,
        "test_user",
        None,
        None,
    )
    assert found.is_test_user


async def test_someone_who_joined_before_gets_a_free_month_of_pribadi(databases: Databases) -> None:
    user_id = await person_who_joined(databases, BEFORE_START)
    found = await _plan(databases, user_id, datetime(2027, 2, 27, tzinfo=UTC))
    assert found is not None
    assert (found.plan, found.reason, found.ends_on) == (
        PlanName.PRIBADI,
        "free_month",
        date(2027, 2, 28),
    )


async def test_the_free_month_has_three_extra_days_then_is_unpaid(databases: Databases) -> None:
    user_id = await person_who_joined(databases, BEFORE_START)
    in_grace = await _plan(databases, user_id, datetime(2027, 3, 3, 5, tzinfo=UTC))
    after = await _plan(databases, user_id, datetime(2027, 3, 4, 5, tzinfo=UTC))
    assert in_grace is not None and (in_grace.plan, in_grace.reason) == (PlanName.PRIBADI, "grace")
    assert after is not None and (after.reason, after.ends_on) == ("unpaid", date(2027, 2, 28))
    assert after.unpaid is not None and after.unpaid.frozen_on == date(2027, 3, 4)
    assert after.payment_waiting is None


@pytest.mark.parametrize(
    ("state", "waiting"),
    [
        (RequestState.PROOF_SENT, "check"),
        (RequestState.APPROVED, "start"),
        (RequestState.WAITING_PAYMENT, None),
        (RequestState.REJECTED, None),
    ],
)
async def test_an_unpaid_account_says_what_payment_waits(
    databases: Databases, state: RequestState, waiting: PaymentWaiting | None
) -> None:
    user_id = await person_who_joined(databases, BEFORE_START)
    await ask_for_a_renewal(databases, user_id, state, datetime(2027, 3, 5, tzinfo=UTC))
    async with databases.owner.begin() as connection:  # an approval's days begin later
        await connection.execute(
            update(payment_requests)
            .where(payment_requests.c.state == RequestState.APPROVED)
            .values(code="12345", starts_by=date(2027, 3, 13))
        )
    found = await _plan(databases, user_id, datetime(2027, 3, 10, 5, tzinfo=UTC))
    assert found is not None and (found.reason, found.payment_waiting) == ("unpaid", waiting)


async def test_the_newest_end_names_the_unpaid_days_however_long_ago(
    databases: Databases,
) -> None:
    """The free month ended 28 February; a month paid later, with a gap, ended 30 April."""
    user_id = await person_who_joined(databases, BEFORE_START)
    await add_paid_period(databases, user_id, date(2027, 4, 1), date(2027, 4, 30))
    found = await _plan(databases, user_id, datetime(2027, 9, 1, 5, tzinfo=UTC))
    assert found is not None and (found.reason, found.ends_on) == ("unpaid", date(2027, 4, 30))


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
    ("now", "reason"),
    [
        (datetime(2027, 4, 3, 5, tzinfo=UTC), "grace"),  # 3 April: the last extra day
        (datetime(2027, 4, 4, 5, tzinfo=UTC), "unpaid"),
    ],
)
async def test_a_paid_period_has_three_extra_days(
    databases: Databases, now: datetime, reason: str
) -> None:
    user_id = await person_who_joined(databases, datetime(2027, 2, 5, tzinfo=UTC))
    await add_paid_period(databases, user_id, date(2027, 3, 1), date(2027, 3, 31))
    found = await _plan(databases, user_id, now)
    assert found is not None and found.reason == reason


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


async def test_a_moment_before_the_account_was_made_counts_as_its_free_month(
    databases: Databases,
) -> None:
    user_id = await person_who_joined(databases, datetime(2027, 3, 1, tzinfo=UTC))
    found = await _plan(databases, user_id, datetime(2027, 2, 20, tzinfo=UTC))
    assert found is not None and (found.reason, found.ends_on) == ("free_month", date(2027, 3, 31))
