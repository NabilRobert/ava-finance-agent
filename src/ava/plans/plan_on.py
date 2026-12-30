"""Which plan a person is on at a moment (D129).

Pribadi while a paid period covers their day, or for the 3 days of grace after one ends.
People who joined before plans started are on Pribadi for one month from that day, worked
out from `users.created_at` with no row written, with the same grace after it. Everyone
else is on Gratis. Days are the person's own (their time zone, D43).

Before plans start (`plans_start_on` unset or still to come) there is no plan at all:
`plan_on` gives None and every limit stays as it was.
"""

import calendar
import uuid
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from typing import Final, Literal
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.plan_tables import paid_periods
from ava.content.tables import users
from ava.people.default_zone import DEFAULT_TIME_ZONE
from ava.plans.catalog import PlanName
from ava.plans.unpaid import GRACE_DAYS, UnpaidDates, unpaid_dates

GRACE: Final = timedelta(days=GRACE_DAYS)  # after a paid period or the free month ends

# Why the person is on their plan: a paid period, the free month, the grace after either,
# unpaid (frozen for not paying, D160), a test user (D160, never pays), or Gratis. Gratis
# goes with D160's core; "unpaid" and "test_user" are given once it lands.
type PlanReason = Literal["paid", "free_month", "grace", "unpaid", "test_user", "gratis"]


@dataclass(frozen=True)
class PlanToday:
    plan: PlanName
    reason: PlanReason
    # The last day of Pribadi, paid periods that follow on without a gap included; for
    # grace, the day it ended. None on Gratis.
    ends_on: date | None
    today: date  # the person's own day
    zone: ZoneInfo
    # D160: when the account freezes for not paying and is deleted, if nothing more is paid;
    # past while unpaid. None for a test user, or with no end to count from.
    unpaid: UnpaidDates | None = None
    # D160: a proof waits for the admin's check, which stops the freeze and the deletion.
    is_proof_waiting: bool = False
    is_test_user: bool = False  # users.is_test_user (D160): never pays, frozen or deleted


def last_day_of_month_from(first_day: date) -> date:
    """The last day of one month that starts on `first_day`: the day before the same day of
    the next month, or the next month's last day when it has no such day (31 January runs
    to 28 February)."""
    year, month = (
        (first_day.year + 1, 1) if first_day.month == 12 else (first_day.year, first_day.month + 1)
    )
    days_in_next = calendar.monthrange(year, month)[1]
    if first_day.day > days_in_next:
        return date(year, month, days_in_next)
    return date(year, month, first_day.day) - timedelta(days=1)


def plans_are_on(starts_on: date | None, today: date) -> bool:
    return starts_on is not None and today >= starts_on


async def plan_on(
    connection: AsyncConnection, user_id: uuid.UUID, now: datetime, starts_on: date | None
) -> PlanToday | None:
    """The person's plan at `now`; None before plans start."""
    person = (
        await connection.execute(
            select(users.c.time_zone, users.c.created_at, users.c.is_test_user).where(
                users.c.user_id == user_id
            )
        )
    ).one()
    zone = ZoneInfo(person.time_zone or DEFAULT_TIME_ZONE)
    today = now.astimezone(zone).date()
    if starts_on is None or not plans_are_on(starts_on, today):
        return None
    stretches = await _paid_stretches(connection, user_id, today)
    free_month: tuple[date, date] | None = None
    if person.created_at.astimezone(zone).date() < starts_on:
        free_month = (starts_on, last_day_of_month_from(starts_on))
        stretches.append(free_month)
    found = _plan_from(_joined(stretches), today, zone)
    if found.reason == "paid" and free_month is not None and today <= free_month[1]:
        found = PlanToday(found.plan, "free_month", found.ends_on, today, zone)
    return _with_d160_fields(found, is_test_user=person.is_test_user)


def _with_d160_fields(found: PlanToday, *, is_test_user: bool) -> PlanToday:
    """D160's fields, before its core lands: the test user mark, and the unpaid dates
    counted from the plan's end. The freeze itself isn't applied yet."""
    if is_test_user or found.ends_on is None:
        return replace(found, is_test_user=is_test_user)
    return replace(found, unpaid=unpaid_dates(found.ends_on))


async def _paid_stretches(
    connection: AsyncConnection, user_id: uuid.UUID, today: date
) -> list[tuple[date, date]]:
    """The person's paid periods that haven't ended more than the grace ago."""
    rows = await connection.execute(
        select(paid_periods.c.first_day, paid_periods.c.last_day).where(
            paid_periods.c.user_id == user_id,
            paid_periods.c.plan == PlanName.PRIBADI,
            paid_periods.c.last_day >= today - GRACE,
        )
    )
    return [(row.first_day, row.last_day) for row in rows]


def _joined(stretches: list[tuple[date, date]]) -> list[tuple[date, date]]:
    """Stretches that touch or overlap made one: a period paid early follows on."""
    joined: list[tuple[date, date]] = []
    for first, last in sorted(stretches):
        if joined and first <= joined[-1][1] + timedelta(days=1):
            joined[-1] = (joined[-1][0], max(joined[-1][1], last))
        else:
            joined.append((first, last))
    return joined


def _plan_from(stretches: list[tuple[date, date]], today: date, zone: ZoneInfo) -> PlanToday:
    for first, last in stretches:
        if first <= today <= last:
            return PlanToday(PlanName.PRIBADI, "paid", last, today, zone)
    ended = [last for _, last in stretches if last < today <= last + GRACE]
    if ended:
        return PlanToday(PlanName.PRIBADI, "grace", max(ended), today, zone)
    return PlanToday(PlanName.GRATIS, "gratis", None, today, zone)
