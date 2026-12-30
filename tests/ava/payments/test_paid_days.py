"""Which days a payment opens (D134): in the person's own zone, after the plan they are on,
and with no gap when an earlier payment is undone."""

from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import update

from ava.content.tables import users
from ava.payments.activation import activate
from ava.payments.admin_filters import PaymentQuery
from ava.payments.admin_list import list_payments
from ava.payments.decisions import approve, undo
from ava.payments.periods import last_day_after
from ava.payments.requests import PlanRequest
from ava.plans.plan_on import PlanReason, last_day_of_month_from, plan_on

from ...conftest import Databases
from ...support.payments import (
    STARTS_ON,
    Payer,
    add_payer,
    approved,
    days_later,
    request_states,
    stored,
    with_a_proof,
)

NOON = datetime(2027, 3, 10, 5, tzinfo=UTC)  # 12:00 in Jakarta


async def _send_code(databases: Databases, payer: Payer, request: PlanRequest, at: datetime) -> str:
    async with databases.app.begin() as connection:
        done = await activate(connection, payer.user_id, request.code, at, STARTS_ON)
    return done.status


async def _paid_through(
    databases: Databases, payer: Payer, at: datetime, months: int = 1
) -> PlanRequest:
    """A request approved and switched on at the same moment."""
    request = await approved(databases, payer, at, months)
    assert await _send_code(databases, payer, request, at) == "active"
    return await stored(databases, request.request_id)


async def _plan(databases: Databases, payer: Payer, at: datetime) -> tuple[PlanReason, date | None]:
    async with databases.app.connect() as connection:
        found = await plan_on(connection, payer.user_id, at, STARTS_ON)
    assert found is not None
    return found.reason, found.ends_on


@pytest.mark.parametrize(
    ("first_day", "months", "last_day"),
    [
        (date(2027, 3, 10), 1, date(2027, 4, 9)),
        (date(2027, 3, 10), 12, date(2028, 3, 9)),
        (date(2027, 1, 31), 1, date(2027, 2, 28)),
        (date(2027, 1, 31), 2, date(2027, 3, 31)),
        (date(2027, 12, 1), 1, date(2027, 12, 31)),
        (date(2028, 2, 29), 12, date(2029, 2, 28)),
    ],
)
def test_months_are_counted_from_the_day_they_start(
    first_day: date, months: int, last_day: date
) -> None:
    assert last_day_after(first_day, months) == last_day


@pytest.mark.parametrize("day", [date(2027, 1, 31), date(2027, 3, 10), date(2028, 2, 29)])
def test_months_bought_together_run_as_long_as_bought_one_by_one(day: date) -> None:
    first = last_day_after(day, 1)
    assert first == last_day_of_month_from(day)  # as the free month is counted
    assert last_day_after(day, 2) == last_day_after(first + timedelta(days=1), 1)


async def test_a_code_starts_the_plan_on_the_persons_own_day(databases: Databases) -> None:
    late_evening_utc = datetime(2027, 3, 10, 18, tzinfo=UTC)  # already the 11th in Jakarta
    jakarta = await add_payer(databases)
    london = await add_payer(databases, zone="Europe/London")
    for payer in (jakarta, london):
        await _paid_through(databases, payer, late_evening_utc)
    assert await _plan(databases, jakarta, late_evening_utc) == ("paid", date(2027, 4, 10))
    assert await _plan(databases, london, late_evening_utc) == ("paid", date(2027, 4, 9))


async def test_an_early_renewal_follows_on_from_the_paid_days(databases: Databases) -> None:
    payer = await add_payer(databases)
    await _paid_through(databases, payer, NOON)  # 10 March to 9 April
    renewal = await _paid_through(databases, payer, days_later(NOON, 5))
    assert (renewal.first_day, renewal.last_day) == (date(2027, 4, 10), date(2027, 5, 9))
    assert await _plan(databases, payer, days_later(NOON, 5)) == ("paid", date(2027, 5, 9))


async def test_paying_in_the_free_month_starts_after_it(databases: Databases) -> None:
    joined_before = datetime(2026, 9, 1, tzinfo=UTC)
    payer = await add_payer(databases, joined=joined_before)
    request = await _paid_through(databases, payer, datetime(2026, 10, 10, tzinfo=UTC))
    assert (request.first_day, request.last_day) == (date(2026, 11, 1), date(2026, 11, 30))


async def test_a_renewal_in_the_grace_is_on_before_its_code_is_sent(databases: Databases) -> None:
    payer = await add_payer(databases)
    await _paid_through(databases, payer, NOON)  # ends 9 April
    in_grace = datetime(2027, 4, 11, 5, tzinfo=UTC)
    renewal = await approved(databases, payer, in_grace)
    assert await _send_code(databases, payer, renewal, in_grace) == "already_active"
    assert (await stored(databases, renewal.request_id)).first_day == date(2027, 4, 11)


async def test_with_no_code_sent_the_plan_starts_on_the_third_day(databases: Databases) -> None:
    payer = await add_payer(databases)
    request = await approved(databases, payer, NOON)
    assert request.starts_by == date(2027, 3, 13)
    last_moment_before = datetime(2027, 3, 12, 16, 59, tzinfo=UTC)  # 23:59 on the 12th there
    midnight = datetime(2027, 3, 12, 17, tzinfo=UTC)
    # Nothing has touched the request in between: no job, no page, no code.
    # Unpaid since the free month ended on 1 November (payers join on 2 October).
    assert await _plan(databases, payer, last_moment_before) == ("unpaid", date(2026, 11, 1))
    assert await _plan(databases, payer, midnight) == ("paid", date(2027, 4, 12))


async def test_a_renewal_approved_in_the_grace_leaves_no_day_unpaid(
    databases: Databases,
) -> None:
    payer = await add_payer(databases)
    await _paid_through(databases, payer, NOON)  # ends 9 April
    last_grace_day = datetime(2027, 4, 12, 5, tzinfo=UTC)
    renewal = await approved(databases, payer, last_grace_day)
    assert (renewal.starts_by, renewal.first_day) == (date(2027, 4, 12), date(2027, 4, 12))
    assert (await _plan(databases, payer, days_later(last_grace_day, 1)))[0] == "paid"


@pytest.mark.parametrize(
    ("days_after_the_end", "first_day_after_the_end"),
    # While covered: the day after. In the three days' grace: that day. Then three days on.
    [(-5, 1), (0, 1), (1, 1), (2, 2), (3, 3), (4, 7)],
)
@pytest.mark.parametrize("is_free_month", [False, True])
async def test_a_payment_starts_by_what_the_person_is_on_at_the_approval(
    databases: Databases, is_free_month: bool, days_after_the_end: int, first_day_after_the_end: int
) -> None:
    if is_free_month:
        payer = await add_payer(databases, joined=datetime(2026, 9, 1, tzinfo=UTC))
        end = date(2026, 10, 31)  # STARTS_ON is 1 October
    else:
        payer = await add_payer(databases)
        end = (await _paid_through(databases, payer, NOON)).last_day or date.max
    noon_at_the_end = datetime(end.year, end.month, end.day, 5, tzinfo=UTC)
    renewal = await approved(databases, payer, days_later(noon_at_the_end, days_after_the_end))
    expected = end + timedelta(days=first_day_after_the_end)
    assert (renewal.starts_by, renewal.first_day) == (expected, expected)


@pytest.mark.parametrize(
    ("approved_on", "first_day"),
    [
        (datetime(2027, 3, 20, 5, tzinfo=UTC), date(2027, 5, 10)),  # while paid, to 9 May
        (datetime(2027, 5, 9, 5, tzinfo=UTC), date(2027, 5, 12)),  # its last day, then the wait
        (datetime(2027, 5, 20, 5, tzinfo=UTC), date(2027, 5, 23)),  # no paid days left
    ],
)
async def test_a_renewal_approved_while_plans_are_off_follows_on(
    databases: Databases, approved_on: datetime, first_day: date
) -> None:
    payer = await add_payer(databases)
    for _ in range(2):  # 10 March to 9 April, then to 9 May
        await _paid_through(databases, payer, NOON)
    request = await with_a_proof(databases, payer, approved_on)
    async with databases.app.begin() as connection:
        waiting = PaymentQuery("waiting")
        [item] = (await list_payments(connection, waiting, approved_on, None)).items
        renewal = (await approve(connection, request.request_id, approved_on, None)).request
    assert (renewal.starts_by, renewal.first_day) == (first_day, first_day)
    assert item.ends_on_if_approved == renewal.last_day


async def test_moving_to_another_time_zone_costs_no_paid_day(databases: Databases) -> None:
    payer = await add_payer(databases)
    late = datetime(2027, 3, 10, 18, tzinfo=UTC)  # the 11th in Jakarta, the 10th in London
    waiting = await approved(databases, payer, late)
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users).where(users.c.user_id == payer.user_id).values(time_zone="Europe/London")
        )
    kept = await stored(databases, waiting.request_id)
    assert (kept.first_day, kept.last_day) == (date(2027, 3, 14), date(2027, 4, 13))
    assert await _send_code(databases, payer, waiting, late) == "active"
    started = await stored(databases, waiting.request_id)
    assert (started.first_day, started.last_day) == (date(2027, 3, 10), date(2027, 4, 9))


async def test_a_code_sent_after_the_automatic_start_changes_no_days(
    databases: Databases,
) -> None:
    payer = await add_payer(databases)
    request = await approved(databases, payer, NOON)
    assert await _send_code(databases, payer, request, days_later(NOON, 4)) == "already_active"
    after = await stored(databases, request.request_id)
    assert (after.first_day, after.last_day) == (date(2027, 3, 13), date(2027, 4, 12))
    assert await request_states(databases, payer) == ["active"]


async def test_undoing_a_payment_moves_a_later_one_up(databases: Databases) -> None:
    payer = await add_payer(databases)
    first = await _paid_through(databases, payer, NOON)
    second = await _paid_through(databases, payer, NOON, months=3)
    third = await _paid_through(databases, payer, NOON)
    later = days_later(NOON, 5)
    async with databases.app.begin() as connection:
        await undo(connection, first.request_id, later, STARTS_ON)
    undone, moved, last = [
        await stored(databases, each.request_id) for each in (first, second, third)
    ]
    assert (undone.state, undone.first_day) == ("undone", None)
    assert (moved.first_day, moved.last_day) == (date(2027, 3, 15), date(2027, 6, 14))
    assert (last.first_day, last.last_day) == (date(2027, 6, 15), date(2027, 7, 14))


async def test_undoing_moves_an_approved_payment_no_earlier_than_its_own_start(
    databases: Databases,
) -> None:
    payer = await add_payer(databases)
    first = await _paid_through(databases, payer, NOON)
    waiting = await approved(databases, payer, NOON)  # starts by itself on the 13th
    async with databases.app.begin() as connection:
        await undo(connection, first.request_id, days_later(NOON, 1), STARTS_ON)
    moved = await stored(databases, waiting.request_id)
    assert (moved.state, moved.first_day) == ("approved", date(2027, 3, 13))
    assert moved.starts_by == moved.first_day  # the page and the chats name the new day
