"""The paid days a request opens (D134).

An approval writes them at once, from the day the plan starts by itself (`first_day_from`).
A code sent sooner moves them to today. So the plan starts on its day whether or not anyone
opens a page or a nightly job runs: `plan_on` reads the days (D129).

Days never overlap: they start after the current plan's last day when the person is on one,
the free month included, so paying early loses nothing.
"""

import uuid
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Final

from sqlalchemy import ColumnElement, ScalarSelect, delete, func, literal, select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.payment_tables import payment_requests
from ava.content.plan_tables import paid_periods
from ava.payments.requests import PlanRequest, request_from, requests_with_days
from ava.payments.vocabulary import RequestState
from ava.plans.plan_on import PlanToday, last_day_of_month_from, plan_on
from ava.request.owners import person_zone

# How long someone on Gratis may take to send the code before the plan starts without it.
WAIT_FOR_THE_CODE: Final = timedelta(days=3)
_THEIRS = paid_periods.alias("their_periods")  # apart from the periods a query joins


def last_day_after(first_day: date, months: int) -> date:
    """The last of `months` months that start on `first_day`, each beginning the day after
    the one before it. So two months bought together run as long as one month bought twice."""
    last_day = last_day_of_month_from(first_day)
    for _ in range(months - 1):
        last_day = last_day_of_month_from(last_day + timedelta(days=1))
    return last_day


def last_paid_day(user_id: ColumnElement[uuid.UUID]) -> ScalarSelect[date | None]:
    """The end of the last days the person paid for, past or to come; None: they never did."""
    return (
        select(func.max(_THEIRS.c.last_day)).where(_THEIRS.c.user_id == user_id).scalar_subquery()
    )


@dataclass(frozen=True)
class Standing:
    """What the person has on the day new paid days are placed."""

    plan: PlanToday | None  # None while plans are off
    paid_until: date | None  # last_paid_day
    today: date  # their own day


def first_day_from(standing: Standing, approved_on: date | None) -> date:
    """The day newly paid days begin (`_first_day_by_plan`), but never before the last paid
    day has passed. While plans are off no plan says what was paid; the days themselves do."""
    first_day = _first_day_by_plan(standing, approved_on)
    if standing.paid_until is None:
        return first_day
    return max(first_day, standing.paid_until + timedelta(days=1))


def _first_day_by_plan(standing: Standing, approved_on: date | None) -> date:
    """After a paid period or the free month they are on; today in the grace after one, so
    nobody who pays in it drops to Gratis. Only someone on Gratis waits for the code, until
    three days after `approved_on` (None: they sent it, so it is today)."""
    plan = standing.plan
    if plan is not None and plan.reason in ("paid", "free_month") and plan.ends_on is not None:
        return plan.ends_on + timedelta(days=1)
    if approved_on is None or (plan is not None and plan.reason == "grace"):
        return standing.today
    return max(standing.today, approved_on + WAIT_FOR_THE_CODE)


async def standing_of(
    connection: AsyncConnection, user_id: uuid.UUID, now: datetime, starts_on: date | None
) -> Standing:
    zone = await person_zone(connection, user_id)
    return Standing(
        plan=await plan_on(connection, user_id, now, starts_on),
        paid_until=await connection.scalar(select(last_paid_day(literal(user_id)))),
        today=now.astimezone(zone).date(),
    )


async def next_first_day(
    connection: AsyncConnection,
    user_id: uuid.UUID,
    approved_at: datetime | None,
    now: datetime,
    starts_on: date | None,
) -> date:
    """`first_day_from` for the person as they are now. `approved_at` None: the code came."""
    standing = await standing_of(connection, user_id, now, starts_on)
    if approved_at is None:
        return first_day_from(standing, None)
    zone = await person_zone(connection, user_id)
    return first_day_from(standing, approved_at.astimezone(zone).date())


async def place_period(
    connection: AsyncConnection, request: PlanRequest, first_day: date, now: datetime
) -> None:
    """Gives the request its paid days. It has none: `remove_period` took any it had."""
    period_id = uuid.uuid4()
    await connection.execute(
        paid_periods.insert().values(
            period_id=period_id,
            user_id=request.user_id,
            plan=request.plan,
            first_day=first_day,
            last_day=last_day_after(first_day, request.months),
            created_at=now,
        )
    )
    await connection.execute(
        update(payment_requests)
        .where(payment_requests.c.request_id == request.request_id)
        .values(period_id=period_id, starts_by=first_day)
    )


async def take_back_period(
    connection: AsyncConnection, request: PlanRequest, now: datetime, starts_on: date | None
) -> None:
    """Removes the request's paid days, then moves up the ones still to come, so a later
    payment isn't left behind a gap."""
    await remove_period(connection, request)
    today = now.astimezone(await person_zone(connection, request.user_id)).date()
    rows = await connection.execute(
        requests_with_days()
        .where(payment_requests.c.user_id == request.user_id, paid_periods.c.first_day > today)
        .order_by(paid_periods.c.first_day)
    )
    later = [request_from(row) for row in rows.all()]
    for each in later:  # all of them first, or one still to come would push the next one on
        await remove_period(connection, each)
    for each in later:
        approved_at = each.decided_at if each.state == RequestState.APPROVED else None
        first_day = await next_first_day(connection, each.user_id, approved_at, now, starts_on)
        await place_period(connection, each, first_day, now)


async def remove_period(connection: AsyncConnection, request: PlanRequest) -> None:
    held = select(payment_requests.c.period_id).where(
        payment_requests.c.request_id == request.request_id
    )
    await connection.execute(delete(paid_periods).where(paid_periods.c.period_id.in_(held)))
