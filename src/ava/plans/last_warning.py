"""The last warning before an account is deleted for not paying (D160): `before_deletion`, the
only thing Yosan starts while an account is frozen.

It goes on Telegram and by email, and with the next reply on WhatsApp, as every reminder does
(reminder_reads.py). What is different:
- The deletion job's own decision says when it is owed (unpaid_decision.py), so Yosan warns
  exactly when the job would wait for it. A day's reminder is only told that day, so a warning
  that reached nobody is owed again the next day, with a later deletion day.
- `keep_warning_told` is called only once a message was delivered. It keeps the day named, from
  which the 7 days count, with when the wait had last started over as the words were written: if a
  payment was turned down in between, say, the warning doesn't count and a new one is owed.
- The bell gets its copy then too, not when the warning is written, so it only ever names a day
  the job keeps to.
"""

import uuid
from datetime import date, datetime, timedelta
from typing import Final

from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.plan_tables import paid_periods
from ava.content.tables import users
from ava.content.unpaid_tables import kept_start_day
from ava.metadata.vocabulary import ApprovalStatus, OwnerKind
from ava.people.freezing import not_frozen
from ava.plans.named_days import NamedDays
from ava.plans.plan_on import GRACE
from ava.plans.reminder_kinds import ReminderKind
from ava.plans.reminders import OWED_FROM, OwedReminder, add_to_bell, keep_reminder
from ava.plans.unpaid import FROZEN_FOR
from ava.plans.unpaid_decision import (
    NOTICE,
    DayTold,
    UnpaidFacts,
    is_warning_wanted,
    unpaid_decision,
)
from ava.plans.unpaid_facts import record_day_told, unpaid_facts
from ava.request.gates import not_pending

# From a plan's last day to the first day a last warning can be owed, less a day for the zones.
_QUIET_FOR: Final = GRACE + FROZEN_FOR - NOTICE


async def write_last_warnings(
    connection: AsyncConnection, now: datetime, starts_on: date, *, is_deletion_on: bool
) -> int:
    """Writes the warnings owed today that aren't written yet; how many were new. None while
    the start day isn't the one the deletion job knows, as it deletes nobody then either."""
    kept_day = await connection.scalar(select(kept_start_day.c.day))
    if kept_day != starts_on:
        return 0
    written = 0
    for user_id in await _long_unpaid(connection, now):
        facts = await unpaid_facts(connection, user_id, now, starts_on)
        owed = warning_owed(facts, now, is_deletion_on=is_deletion_on)
        if owed is not None:
            written += await keep_reminder(connection, user_id, owed, now)
    return written


def warning_owed(facts: UnpaidFacts, now: datetime, *, is_deletion_on: bool) -> OwedReminder | None:
    """None: no warning is owed today, or it isn't 08:00 yet where they live."""
    plan = facts.plan
    if plan is None or plan.ends_on is None or now.astimezone(plan.zone).time() < OWED_FROM:
        return None
    if not is_warning_wanted(unpaid_decision(facts), is_deletion_on=is_deletion_on):
        return None
    return OwedReminder(
        ReminderKind.BEFORE_DELETION, plan.ends_on, plan.today, plan.is_free_month_used
    )


async def keep_warning_told(
    connection: AsyncConnection, user_id: uuid.UUID, ends_on: date, named: NamedDays, now: datetime
) -> None:
    """A last warning naming `named.deleted_on` was delivered, on any channel. `ends_on` is the
    reminder's, the last day of the plan that ended."""
    if named.deleted_on is None:  # its words need a day, so it was never sent
        return
    told = DayTold(now, named.deleted_on, True, restarted_at=named.restarted_at)
    await record_day_told(connection, user_id, told)
    once_key = f"last_warning:{ends_on.isoformat()}:{named.deleted_on.isoformat()}"
    kind = ReminderKind.BEFORE_DELETION
    await add_to_bell(connection, user_id, OwedReminder(kind, ends_on, ends_on), named, once_key)


async def _long_unpaid(connection: AsyncConnection, now: datetime) -> list[uuid.UUID]:
    """Everyone who may be owed one: nothing paid for a day since `_QUIET_FOR` ago. More than
    that is fine, as the decision has the last word."""
    quiet_since = now - _QUIET_FOR
    paid_since = exists().where(
        paid_periods.c.user_id == users.c.user_id, paid_periods.c.last_day > quiet_since.date()
    )
    rows = await connection.scalars(
        select(users.c.user_id).where(
            ~paid_since,
            users.c.created_at <= quiet_since + timedelta(days=1),
            users.c.is_test_user.is_(False),
            users.c.approval_status == ApprovalStatus.APPROVED,
            not_pending(OwnerKind.USER, users.c.user_id),
            not_frozen(users.c.user_id),
        )
    )
    return list(rows)
