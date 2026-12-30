"""Telling a person their paid plan began, or their frozen account is open again (D160).

On the first day of a paid period that doesn't just carry on paid days, `plan_started` is
owed, or `active_again` when the account was frozen for not paying the day before. It goes
the reminders' way (reminders.py: write_reminder): Telegram at once, WhatsApp with the next
reply, the bell. Its `ends_on` is the plan's last day, so the words say until when.

Ava's reminder loop writes it from 08:00 for a plan that starts by itself. An approval or a
code that starts it today writes it then and there (payments/decisions.py, activation.py), so
someone who just paid hears it at once: `write_plan_start`. An approval also opens a frozen
account at once, before its days begin: an approved request holds off the freeze
(plan_on.PROOF_WAITING_STATES), so `write_approval_start` says `active_again` then, with the
approved days' last day. Each end is told once, whichever way came first.
"""

import uuid
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import delete, exists, func, select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.payment_tables import payment_requests
from ava.content.plan_tables import paid_periods
from ava.content.reminder_tables import plan_reminders
from ava.content.tables import users
from ava.metadata.vocabulary import ApprovalStatus, OwnerKind
from ava.people.freezing import not_frozen
from ava.plans.plan_on import plan_on
from ava.plans.reminder_kinds import PLAN_STARTS, ReminderKind
from ava.plans.reminders import OWED_FROM, OwedReminder, write_reminder
from ava.request.gates import not_pending

# Wide enough to hold every zone's today.
_ZONES_APART = timedelta(days=1)


async def write_plan_starts(connection: AsyncConnection, now: datetime, starts_on: date) -> int:
    """Ava's loop: each plan that begins today and wasn't told yet, from 08:00 in the
    person's zone, as the reminders are; how many were new."""
    written = 0
    for user_id in await _beginning_near(connection, now):
        owed = await plan_start_owed(connection, user_id, now, starts_on, is_morning_needed=True)
        if owed is not None:
            written += await write_reminder(connection, user_id, owed, now)
    return written


async def write_plan_start(
    connection: AsyncConnection, user_id: uuid.UUID, now: datetime, starts_on: date | None
) -> ReminderKind | None:
    """An approval's or a code's: writes the notice at any hour when the plan begins today;
    the kind written, None when none was new. Nothing while plans are off."""
    if starts_on is None:
        return None
    owed = await plan_start_owed(connection, user_id, now, starts_on, is_morning_needed=False)
    if owed is None or not await write_reminder(connection, user_id, owed, now):
        return None
    return owed.kind


async def write_approval_start(
    connection: AsyncConnection, user_id: uuid.UUID, now: datetime, starts_on: date | None
) -> ReminderKind | None:
    """An approval's: the plan begins today, or a frozen account opens now with its days to
    come (their last day from the newest paid period); the kind written, None for none."""
    if starts_on is None:
        return None
    began = await write_plan_start(connection, user_id, now, starts_on)
    if began is not None:
        return began
    if await _opens_a_frozen_account(connection, user_id, now, starts_on):
        return ReminderKind.ACTIVE_AGAIN
    return None


async def _opens_a_frozen_account(
    connection: AsyncConnection, user_id: uuid.UUID, now: datetime, starts_on: date
) -> bool:
    """Writes "active again" when the approval opens an account frozen when it was paid;
    True when it was new."""
    today = await plan_on(connection, user_id, now, starts_on)
    last_day = await connection.scalar(
        select(func.max(paid_periods.c.last_day)).where(paid_periods.c.user_id == user_id)
    )
    if today is None or today.reason != "unpaid" or today.unpaid is None or last_day is None:
        return False
    # Sent before the freeze, a proof held it off: the plan's start is told when its days
    # begin, as "plan started" (bug 280).
    frozen = (today.unpaid.frozen_on, today.zone)
    if not await _was_paid_while_frozen(connection, user_id, last_day, *frozen):
        return False
    if await _was_told(connection, user_id, last_day):
        return False
    owed = OwedReminder(ReminderKind.ACTIVE_AGAIN, last_day, today.today)
    return await write_reminder(connection, user_id, owed, now)


async def mark_opened_told(
    connection: AsyncConnection, user_id: uuid.UUID, last_day: date | None, now: datetime
) -> bool:
    """For someone the web tells on Telegram with the approval itself: whether it opened
    their frozen account, whose notice counts as told, so the bot doesn't send it again."""
    told = await connection.scalar(
        update(plan_reminders)
        .where(
            plan_reminders.c.user_id == user_id,
            plan_reminders.c.kind == ReminderKind.ACTIVE_AGAIN,
            plan_reminders.c.ends_on == last_day,
            plan_reminders.c.told_in_chat_at.is_(None),
        )
        .values(told_in_chat_at=now)
        .returning(plan_reminders.c.user_id)
    )
    return told is not None


async def plan_start_owed(
    connection: AsyncConnection,
    user_id: uuid.UUID,
    now: datetime,
    starts_on: date,
    *,
    is_morning_needed: bool,
) -> OwedReminder | None:
    """The plan-start notice the person's today brings; None for none. `is_morning_needed`:
    none before 08:00 in their zone, for a plan nobody just started."""
    today = await plan_on(connection, user_id, now, starts_on)
    if today is None or today.reason != "paid" or today.ends_on is None:
        return None
    if is_morning_needed and now.astimezone(today.zone).time() < OWED_FROM:
        return None
    if not await _period_begins(connection, user_id, today.today):
        return None
    if await _was_told(connection, user_id, today.ends_on):
        return None
    yesterday = await plan_on(connection, user_id, now - timedelta(days=1), starts_on)
    if yesterday is not None and yesterday.reason == "paid":
        return None  # paid days carry on: nothing begins
    was_frozen = (
        yesterday is not None
        and yesterday.unpaid is not None
        and yesterday.reason == "unpaid"
        and await _was_paid_while_frozen(
            connection, user_id, today.ends_on, yesterday.unpaid.frozen_on, today.zone
        )
    )
    kind = ReminderKind.ACTIVE_AGAIN if was_frozen else ReminderKind.PLAN_STARTED
    return OwedReminder(kind, today.ends_on, today.today)


async def forget_untrue_starts(connection: AsyncConnection, user_id: uuid.UUID) -> None:
    """Deletes plan-start notices whose last day no paid period has any more (an approval
    undone, days a code moved), so a later approval with that day is told again (bug 275).
    Their bell copies stay, as what was said then."""
    holds = exists().where(
        paid_periods.c.user_id == plan_reminders.c.user_id,
        paid_periods.c.last_day == plan_reminders.c.ends_on,
    )
    await connection.execute(
        delete(plan_reminders).where(
            plan_reminders.c.user_id == user_id,
            plan_reminders.c.kind.in_(PLAN_STARTS),
            ~holds,
        )
    )


async def _was_paid_while_frozen(
    connection: AsyncConnection,
    user_id: uuid.UUID,
    last_day: date,
    frozen_on: date,
    zone: ZoneInfo,
) -> bool:
    """The payment for the paid days ending on `last_day` came on or after the first frozen
    day: its proof sent then, or approved then with none. Only then was the account frozen,
    and "active again" true (bug 280); a proof sent in the extra days kept it open."""
    paid_at = await connection.scalar(
        select(func.coalesce(payment_requests.c.proof_sent_at, payment_requests.c.decided_at))
        .join(paid_periods, paid_periods.c.period_id == payment_requests.c.period_id)
        .where(payment_requests.c.user_id == user_id, paid_periods.c.last_day == last_day)
        .order_by(payment_requests.c.decided_at.desc())
        .limit(1)
    )
    return paid_at is not None and paid_at.astimezone(zone).date() >= frozen_on


async def _was_told(connection: AsyncConnection, user_id: uuid.UUID, ends_on: date) -> bool:
    told = await connection.scalar(
        select(
            exists().where(
                plan_reminders.c.user_id == user_id,
                plan_reminders.c.kind.in_(PLAN_STARTS),
                plan_reminders.c.ends_on == ends_on,
            )
        )
    )
    return bool(told)


async def _period_begins(connection: AsyncConnection, user_id: uuid.UUID, day: date) -> bool:
    begins = await connection.scalar(
        select(exists().where(paid_periods.c.user_id == user_id, paid_periods.c.first_day == day))
    )
    return bool(begins)


async def _beginning_near(connection: AsyncConnection, now: datetime) -> list[uuid.UUID]:
    """Everyone let in whose paid period begins near today; plan_on decides the rest."""
    today = now.date()
    begins = exists().where(
        paid_periods.c.user_id == users.c.user_id,
        paid_periods.c.first_day.between(today - _ZONES_APART, today + _ZONES_APART),
    )
    rows = await connection.scalars(
        select(users.c.user_id).where(
            begins,
            users.c.approval_status == ApprovalStatus.APPROVED,
            not_pending(OwnerKind.USER, users.c.user_id),
            not_frozen(users.c.user_id),
        )
    )
    return list(rows)
