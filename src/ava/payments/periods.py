"""The paid days a request opens (D134).

An approval writes them at once, starting on the day the plan would start by itself, three
days on. A code sent sooner moves them to today. So the plan starts on its day whether or
not anyone opens a page or a nightly job runs: `plan_on` reads the days (D129).

Days never overlap: they start after the current plan's last day when the person is on one,
the free month included, so paying early loses nothing.
"""

import calendar
import uuid
from datetime import date, datetime, timedelta

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.payment_tables import payment_requests
from ava.content.plan_tables import paid_periods
from ava.payments.requests import PlanRequest, request_from, requests_with_days
from ava.payments.vocabulary import RequestState
from ava.plans.plan_on import plan_on
from ava.request.owners import person_zone

MONTHS_IN_YEAR = 12


def last_day_after(first_day: date, months: int) -> date:
    """The last of `months` months that start on `first_day`: the day before the same day
    that many months on, or that month's last day when it has no such day (31 January and
    one month runs to 28 February). One month gives plan_on.last_day_of_month_from."""
    months_on = first_day.month - 1 + months
    year, month = first_day.year + months_on // MONTHS_IN_YEAR, months_on % MONTHS_IN_YEAR + 1
    days_in_month = calendar.monthrange(year, month)[1]
    if first_day.day > days_in_month:
        return date(year, month, days_in_month)
    return date(year, month, first_day.day) - timedelta(days=1)


async def place_period(
    connection: AsyncConnection,
    request: PlanRequest,
    not_before: date | None,
    now: datetime,
    starts_on: date | None,
) -> None:
    """Gives the request its paid days: from today, or the day after the person's current
    plan ends, and not before `not_before` (None: as soon as that). Days it already had are
    replaced."""
    await _remove_period(connection, request)
    first_day = await _next_free_day(connection, request.user_id, now, starts_on)
    if not_before is not None:
        first_day = max(first_day, not_before)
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
        .values(period_id=period_id)
    )


async def take_back_period(
    connection: AsyncConnection, request: PlanRequest, now: datetime, starts_on: date | None
) -> None:
    """Removes the request's paid days, then moves up the ones still to come, so a later
    payment isn't left behind a gap."""
    await _remove_period(connection, request)
    today = now.astimezone(await person_zone(connection, request.user_id)).date()
    rows = await connection.execute(
        requests_with_days()
        .where(payment_requests.c.user_id == request.user_id, paid_periods.c.first_day > today)
        .order_by(paid_periods.c.first_day)
    )
    later = [request_from(row) for row in rows.all()]
    for each in later:  # all of them first, or one still to come would push the next one on
        await _remove_period(connection, each)
    for each in later:
        not_before = each.starts_by if each.state == RequestState.APPROVED else None
        await place_period(connection, each, not_before, now, starts_on)


async def _remove_period(connection: AsyncConnection, request: PlanRequest) -> None:
    held = select(payment_requests.c.period_id).where(
        payment_requests.c.request_id == request.request_id
    )
    await connection.execute(delete(paid_periods).where(paid_periods.c.period_id.in_(held)))


async def _next_free_day(
    connection: AsyncConnection, user_id: uuid.UUID, now: datetime, starts_on: date | None
) -> date:
    """Today, or the day after a paid period or the free month they are on. In the grace
    after one, and on Gratis, it is today."""
    plan = await plan_on(connection, user_id, now, starts_on)
    if plan is None:  # plans are off: an approval still keeps the days that were paid for
        return now.astimezone(await person_zone(connection, user_id)).date()
    if plan.reason in ("paid", "free_month") and plan.ends_on is not None:
        return plan.ends_on + timedelta(days=1)
    return plan.today
