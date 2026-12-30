"""Which written reminders each channel still owes, and marking them told (D138).

`reminders.py` writes a row once it is owed; this reads it for the chats and the web:
- the chats get only the newest one, and only on the person's day it was owed, so a bot
  that was down never says "today is the last day" on the wrong day. Telegram reads every
  such row at once (`due_telegram_reminders`); WhatsApp reads one person's with their next
  reply (`owed_whatsapp_reminder`), since Yosan never writes first there;
- the web shows the newest one not closed yet for a week, since its words carry dates. Not
  one that says the end is still to come once the person's day is past it (bug 191): the
  extra days and the freeze are explained on the Paket page.

Every read leaves out a reminder that stopped being true after it was written: a renewal
was paid (a later paid period) or now waits for the admin. A test user (D161), or a person
paused or waiting to be deleted, gets none.
"""

import uuid
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Final

from sqlalchemy import (
    ColumnElement,
    Date,
    Label,
    Select,
    cast,
    exists,
    func,
    or_,
    select,
    update,
)
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.plan_tables import paid_periods
from ava.content.reminder_tables import plan_reminders
from ava.content.tables import users
from ava.metadata.vocabulary import ApprovalStatus, OwnerKind
from ava.offered_languages import handed_out_language
from ava.people.default_zone import DEFAULT_TIME_ZONE
from ava.people.freezing import not_frozen
from ava.plans.plan_on import proof_waits
from ava.plans.reminder_kinds import PLAN_STARTS, ReminderKind
from ava.request.gates import not_pending

SHOWN_ON_THE_WEB_FOR: Final = timedelta(days=7)
# The reminders whose words say the plan's end is still to come.
BEFORE_THE_END: Final = (ReminderKind.ENDS_SOON, ReminderKind.LAST_DAY)


@dataclass(frozen=True)
class DueReminder:
    user_id: uuid.UUID
    kind: ReminderKind
    ends_on: date  # the plan's last day
    # D160: the end is a free month cut short, as one was used before (part 2 words it).
    is_free_month_used: bool = False
    first_day: date | None = None  # of the paid period ending then; None for a free month


@dataclass(frozen=True)
class TelegramReminder:
    reminder: DueReminder
    telegram_user_id: int
    language: str | None  # Telegram's language for them; None when it never said


async def due_telegram_reminders(
    connection: AsyncConnection, now: datetime
) -> list[TelegramReminder]:
    """The newest untold reminder of everyone on Telegram, owed today on their clock."""
    query = (
        _chat_reminders(now)
        .add_columns(users.c.telegram_user_id, handed_out_language())
        .where(users.c.telegram_user_id.is_not(None))
    )
    rows = await connection.execute(query)
    return [
        TelegramReminder(
            _due(row.user_id, row.kind, row.ends_on, row.is_free_month_used, row.first_day),
            int(row.telegram_user_id),
            row.language,
        )
        for row in rows
    ]


async def owed_whatsapp_reminder(
    connection: AsyncConnection, user_id: uuid.UUID, now: datetime
) -> DueReminder | None:
    """None for someone with Telegram: the bot tells them, so a reminder comes once."""
    query = _chat_reminders(now).where(
        users.c.user_id == user_id, users.c.telegram_user_id.is_(None)
    )
    row = (await connection.execute(query)).first()
    return None if row is None else _due(*row)


async def owed_web_reminder(
    connection: AsyncConnection, user_id: uuid.UUID, now: datetime
) -> DueReminder | None:
    query = (
        still_true_reminders(now)
        .where(
            users.c.user_id == user_id,
            plan_reminders.c.seen_on_web_at.is_(None),
            plan_reminders.c.owed_at >= now - SHOWN_ON_THE_WEB_FOR,
            _end_still_to_come(now),
        )
        .order_by(plan_reminders.c.owed_at.desc())
        .limit(1)
    )
    row = (await connection.execute(query)).first()
    return None if row is None else _due(*row)


async def mark_told_in_chat(
    connection: AsyncConnection, reminder: DueReminder, now: datetime
) -> None:
    """Every untold row of the kind and end: the earlier days' are no longer owed (D160)."""
    await connection.execute(
        update(plan_reminders)
        .where(_is_the_one(reminder), plan_reminders.c.told_in_chat_at.is_(None))
        .values(told_in_chat_at=now)
    )


async def mark_seen_on_web(
    connection: AsyncConnection, reminder: DueReminder, now: datetime
) -> None:
    """Closing the pop-up closes the older ones too: the newest said all they said."""
    shown_owed_at = select(func.max(plan_reminders.c.owed_at)).where(_is_the_one(reminder))
    await connection.execute(
        update(plan_reminders)
        .where(
            plan_reminders.c.user_id == reminder.user_id,
            plan_reminders.c.owed_at <= shown_owed_at.scalar_subquery(),
            plan_reminders.c.seen_on_web_at.is_(None),
        )
        .values(seen_on_web_at=now)
    )


def owed_today(now: datetime) -> ColumnElement[bool]:
    """The reminder was owed on the person's today: its words, "today is the last day" among
    them, are still true. For the chats and the emails."""
    return _day_of_person(plan_reminders.c.owed_at) == _day_of_person(now)


def _end_still_to_come(now: datetime) -> ColumnElement[bool]:
    """A reminder about the end only up to the end itself, on the person's own day."""
    return or_(
        plan_reminders.c.kind.not_in(BEFORE_THE_END),
        plan_reminders.c.ends_on >= _day_of_person(now),
    )


def _day_of_person(moment: datetime | ColumnElement[datetime]) -> ColumnElement[date]:
    """The day `moment` falls on in the person's own time zone (D43)."""
    zone = func.coalesce(users.c.time_zone, DEFAULT_TIME_ZONE)
    return cast(func.timezone(zone, moment), Date)


def _chat_reminders(now: datetime) -> Select[uuid.UUID, ReminderKind, date, bool, date | None]:
    return (
        still_true_reminders(now)
        .where(plan_reminders.c.told_in_chat_at.is_(None), owed_today(now))
        .ext(distinct_on(users.c.user_id))
        .order_by(users.c.user_id, plan_reminders.c.owed_at.desc())
    )


def still_true_reminders(
    now: datetime,
) -> Select[uuid.UUID, ReminderKind, date, bool, date | None]:
    """Reminders whose person, kind and end are still true: no renewal paid or waiting for
    the admin since, and a person let in who has to pay, neither paused nor waiting to be
    deleted."""
    renewed = exists().where(
        paid_periods.c.user_id == plan_reminders.c.user_id,
        paid_periods.c.last_day > plan_reminders.c.ends_on,
    )
    waiting = proof_waits(plan_reminders.c.user_id, _day_of_person(now))
    # The reminder's end was a cut free month, which the admin has since given back (D161).
    cut_undone = plan_reminders.c.is_free_month_used & users.c.free_month_ends_on.is_(None)
    start_holds = exists().where(
        paid_periods.c.user_id == plan_reminders.c.user_id,
        paid_periods.c.last_day == plan_reminders.c.ends_on,
    )
    return (
        select(
            users.c.user_id,
            plan_reminders.c.kind,
            plan_reminders.c.ends_on,
            is_free_month_used(),
            _first_paid_day(),
        )
        .join(users, users.c.user_id == plan_reminders.c.user_id)
        .where(
            ~renewed,
            # A plan's start is true whatever waits (an approval that began it today is
            # "approved" until the next read settles it), but only while its days hold:
            # an undo or a code that moves them leaves it untrue (bug 275).
            plan_reminders.c.kind.not_in(PLAN_STARTS) & ~waiting
            | plan_reminders.c.kind.in_(PLAN_STARTS) & start_holds,
            users.c.approval_status == ApprovalStatus.APPROVED,
            users.c.is_test_user.is_(False),  # made one since it was written (D161)
            ~cut_undone,
            not_pending(OwnerKind.USER, users.c.user_id),
            not_frozen(users.c.user_id),
        )
    )


def is_free_month_used() -> ColumnElement[bool]:
    """The reminder's end is the person's free month cut short (D160): plan_on's answer,
    kept on the row when it was owed, so there is one rule."""
    return plan_reminders.c.is_free_month_used


def _is_the_one(reminder: DueReminder) -> ColumnElement[bool]:
    return (
        (plan_reminders.c.user_id == reminder.user_id)
        & (plan_reminders.c.kind == reminder.kind)
        & (plan_reminders.c.ends_on == reminder.ends_on)
    )


def _first_paid_day() -> Label[date | None]:
    """The first day of the paid period a reminder ends with: what a plan start says the
    days run from (D160). None when no paid period ends there, as for a free month's end."""
    return (
        select(func.min(paid_periods.c.first_day))
        .where(
            paid_periods.c.user_id == plan_reminders.c.user_id,
            paid_periods.c.last_day == plan_reminders.c.ends_on,
        )
        .scalar_subquery()
        .label("first_day")
    )


def _due(
    user_id: uuid.UUID, kind: ReminderKind, ends_on: date, is_used: bool, first_day: date | None
) -> DueReminder:
    return DueReminder(user_id, kind, ends_on, is_used, first_day)
