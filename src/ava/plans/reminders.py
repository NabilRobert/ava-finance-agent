"""Which reminders a plan's end brings, and writing them down once they are owed (D137).

Daily since D160, for a paid stretch and for the free month, worked out in the person's own
zone as plan_on is:
- `ends_soon` on each of the 3 days before the last day;
- `last_day` on the last day, when the 3 extra days begin tomorrow;
- `extra_day` on the first and second extra days, `last_extra_day` on the third: the
  account freezes tomorrow.
Nothing is owed while frozen but one last warning, which last_warning.py writes.

plan_on already joins paid periods that follow on, so a renewal that was paid moves the
end and no reminder is owed for the old one. A renewal waiting for the admin (the proof
sent, or approved and not yet switched on) stops them too: the person did what they
could. One waiting for a transfer doesn't.

Nothing is owed before 08:00 in the person's zone, so nobody is woken by one. Ava's loop
(`plan_reminder_loop.py`) calls `write_owed_reminders` every few minutes; a row is written
once (its key is the person, the kind, the plan's last day and the day owed), and each channel then
tells it in its own way (D138); the bell gets its own copy as each is written (D142).
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Final

from sqlalchemy import exists, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.bell.kinds import NoticeKind
from ava.bell.person_notices import add_notice
from ava.content.plan_tables import paid_periods
from ava.content.reminder_tables import plan_reminders
from ava.content.tables import users
from ava.metadata.vocabulary import ApprovalStatus, OwnerKind
from ava.people.freezing import not_frozen
from ava.plans.catalog import PlanName
from ava.plans.named_days import NamedDays
from ava.plans.plan_on import GRACE, PlanReason, PlanToday, last_day_of_month_from, plan_on
from ava.plans.reminder_kinds import ReminderKind
from ava.plans.unpaid import GRACE_DAYS, unpaid_dates
from ava.plans.usage import made_since
from ava.request.gates import not_pending

OWED_FROM: Final = time(8)  # in the person's own zone
ENDS_SOON_DAYS: Final = 3
# Every reminder ends Pribadi: a paid stretch, or the free month, which is Pribadi too.
BELL_KINDS: Final = {
    ReminderKind.ENDS_SOON: NoticeKind.PLAN_ENDS_SOON,
    ReminderKind.LAST_DAY: NoticeKind.PLAN_ENDS_TODAY,
    ReminderKind.EXTRA_DAY: NoticeKind.PLAN_EXTRA_DAY,
    ReminderKind.LAST_EXTRA_DAY: NoticeKind.PLAN_FREEZES_TOMORROW,
    ReminderKind.BEFORE_DELETION: NoticeKind.PLAN_DELETION_SOON,
    ReminderKind.PLAN_STARTED: NoticeKind.PLAN_STARTED,
    ReminderKind.ACTIVE_AGAIN: NoticeKind.PLAN_ACTIVE_AGAIN,
}
# Wide enough to hold every zone's today, and the grace's last day yesterday.
_NEAR_BEFORE: Final = GRACE + timedelta(days=2)
_NEAR_AFTER: Final = timedelta(days=ENDS_SOON_DAYS + 1)
# A free month runs from the day one joins (D160): anyone who joined within this much may
# have its end near today. A month is at most 31 days, then the margin above, then a day for
# the zones.
_FREE_MONTH_REACH: Final = timedelta(days=31) + _NEAR_BEFORE + timedelta(days=1)


@dataclass(frozen=True)
class OwedReminder:
    kind: ReminderKind
    ends_on: date  # the last day of the plan it is about
    owed_on: date  # the person's day it is owed: one a day (D160)
    is_free_month_used: bool = False  # PlanToday's: the end is a free month cut short


def reminder_owed(today: PlanToday, local_time: time) -> OwedReminder | None:
    """The reminder today brings, from today's plan; None for none."""
    if local_time < OWED_FROM or today.ends_on is None:  # a test user has no end
        return None
    kind = _kind_on(today.reason, (today.ends_on - today.today).days)
    if kind is None:
        return None
    return OwedReminder(kind, today.ends_on, today.today, today.is_free_month_used)


def _kind_on(reason: PlanReason, days_left: int) -> ReminderKind | None:
    """`days_left` to the plan's last day: 0 on it, below 0 in the extra days after it."""
    if reason in ("paid", "free_month"):
        if days_left == 0:
            return ReminderKind.LAST_DAY
        return ReminderKind.ENDS_SOON if days_left <= ENDS_SOON_DAYS else None
    if reason == "grace":  # plan_on says so only on the 3 extra days
        return ReminderKind.LAST_EXTRA_DAY if -days_left == GRACE_DAYS else ReminderKind.EXTRA_DAY
    return None  # frozen: nothing (see the module's docstring)


async def write_owed_reminders(connection: AsyncConnection, now: datetime, starts_on: date) -> int:
    """Writes each reminder owed now that isn't written yet; how many were new."""
    written = 0
    for user_id in await _people_near_an_end(connection, now, starts_on):
        owed = await _owed_to(connection, user_id, now, starts_on)
        if owed is None:
            continue
        written += await write_reminder(connection, user_id, owed, now)
    return written


async def write_reminder(
    connection: AsyncConnection, user_id: uuid.UUID, owed: OwedReminder, now: datetime
) -> bool:
    """The reminder, and its copy in the bell (D142) in the same transaction; False when it
    was written before. The bell's once_key keeps its copy once too. Also the plan-start
    notices' (plan_starts.py)."""
    if not await keep_reminder(connection, user_id, owed, now):
        return False
    dates = unpaid_dates(owed.ends_on)
    days = NamedDays(dates.frozen_on, dates.deleted_on)
    once_key = f"plan_reminder:{owed.kind.value}:{owed.ends_on.isoformat()}:{owed.owed_on}"
    await add_to_bell(connection, user_id, owed, days, once_key)
    return True


async def keep_reminder(
    connection: AsyncConnection, user_id: uuid.UUID, owed: OwedReminder, now: datetime
) -> bool:
    """The reminder for the chats, the web and the emails; False when it was written before."""
    inserted = await connection.scalar(
        insert(plan_reminders)
        .values(
            user_id=user_id,
            kind=owed.kind,
            ends_on=owed.ends_on,
            owed_on=owed.owed_on,
            owed_at=now,
            is_free_month_used=owed.is_free_month_used,
        )
        .on_conflict_do_nothing()
        .returning(plan_reminders.c.user_id)
    )
    return inserted is not None


async def add_to_bell(
    connection: AsyncConnection,
    user_id: uuid.UUID,
    owed: OwedReminder,
    days: NamedDays,
    once_key: str,
) -> None:
    """The reminder's copy in the bell, once per `once_key`."""
    deleted_on = days.deleted_on
    first_day = await _first_paid_day(connection, user_id, owed.ends_on)
    values = {
        "plan": PlanName.PRIBADI.value,
        "first_day": None if first_day is None else first_day.isoformat(),  # "active again"
        "ends_on": owed.ends_on.isoformat(),
        "frozen_on": days.frozen_on.isoformat(),  # D160
        "deleted_on": None if deleted_on is None else deleted_on.isoformat(),
        "is_free_month_used": owed.is_free_month_used,
    }
    await add_notice(connection, user_id, BELL_KINDS[owed.kind], values, once_key)


async def _first_paid_day(
    connection: AsyncConnection, user_id: uuid.UUID, ends_on: date
) -> date | None:
    """The first day of the paid period ending on `ends_on`; None for a free month's end."""
    return await connection.scalar(
        select(func.min(paid_periods.c.first_day)).where(
            paid_periods.c.user_id == user_id, paid_periods.c.last_day == ends_on
        )
    )


async def _owed_to(
    connection: AsyncConnection, user_id: uuid.UUID, now: datetime, starts_on: date
) -> OwedReminder | None:
    today = await plan_on(connection, user_id, now, starts_on)
    # A renewal waiting for the admin is theirs to decide, so no reminder meanwhile.
    if today is None or today.is_payment_waiting:
        return None
    return reminder_owed(today, now.astimezone(today.zone).time())


async def _people_near_an_end(
    connection: AsyncConnection, now: datetime, starts_on: date
) -> list[uuid.UUID]:
    """Everyone a plan's end may bring a reminder today: a paid period ending near today, or
    a free month that may: they joined lately, or before the start, whose free month ends
    near today, or one cut short that ends near today however long ago they joined (bug 279;
    never before the day before plans started, as plan_on: _free_month_end). More than that
    is fine: plan_on decides."""
    today = now.date()
    near = (today - _NEAR_BEFORE, today + _NEAR_AFTER)
    ending_near = exists().where(
        paid_periods.c.user_id == users.c.user_id,
        paid_periods.c.last_day.between(*near),
    )
    free_month_ends = last_day_of_month_from(starts_on)
    is_free_month_near = near[0] <= free_month_ends <= near[1]
    # Joined before the start in some zone: a day's margin past WIB's midnight.
    joined_early = users.c.created_at < made_since(starts_on) + timedelta(days=1)
    joined_lately = users.c.created_at >= datetime.combine(today - _FREE_MONTH_REACH, time(0), UTC)
    cut_end = func.greatest(users.c.free_month_ends_on, starts_on - timedelta(days=1))
    is_cut_near = users.c.free_month_ends_on.is_not(None) & cut_end.between(*near)
    near_ends = [
        ending_near,
        joined_lately,
        is_cut_near,
        *([joined_early] if is_free_month_near else []),
    ]
    whose = or_(*near_ends)
    rows = await connection.scalars(
        select(users.c.user_id).where(
            whose,
            users.c.approval_status == ApprovalStatus.APPROVED,
            not_pending(OwnerKind.USER, users.c.user_id),
            not_frozen(users.c.user_id),
        )
    )
    return list(rows)
