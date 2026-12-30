"""Where a free month cut short ends, and who is reminded of it (src/ava/plans/plan_on.py:
_free_month_end, reminders.py: _people_near_an_end, D160): a cut month ending near today is
reminded however long ago the person joined (bug 279), and it never ends before the day before
its first day, so everyone has the extra days before a freeze."""

import uuid
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import select, update

from ava.content.reminder_tables import plan_reminders
from ava.content.tables import users
from ava.plans.plan_on import PlanToday, plan_on
from ava.plans.reminder_kinds import ReminderKind
from ava.plans.reminder_loop import write_reminders_now

from ...conftest import Databases
from ...support.plans import person_who_joined

STARTS_ON = date(2027, 2, 1)
JOINED_LONG_AGO = datetime(2026, 12, 1, tzinfo=UTC)  # before plans: free 1 to 28 February
WIB = ZoneInfo("Asia/Jakarta")


def _at(day: date) -> datetime:
    return datetime(day.year, day.month, day.day, 9, tzinfo=WIB).astimezone(UTC)


async def _cut_on(databases: Databases, used_on: date) -> uuid.UUID:
    """Joined long ago; a match stored their free month as ending on `used_on`."""
    user_id = await person_who_joined(databases, JOINED_LONG_AGO)
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users).where(users.c.user_id == user_id).values(free_month_ends_on=used_on)
        )
    return user_id


async def _on(databases: Databases, user_id: uuid.UUID, day: date) -> PlanToday:
    async with databases.app.connect() as connection:
        today = await plan_on(connection, user_id, _at(day), STARTS_ON)
    assert today is not None
    return today


async def _reminded(databases: Databases, user_id: uuid.UUID, day: date) -> list[ReminderKind]:
    await write_reminders_now(databases.app, STARTS_ON, _at(day))
    async with databases.app.connect() as connection:
        kinds = await connection.scalars(
            select(plan_reminders.c.kind).where(plan_reminders.c.user_id == user_id)
        )
        return list(kinds)


async def test_a_month_cut_short_long_after_joining_is_reminded(databases: Databases) -> None:
    user_id = await _cut_on(databases, date(2027, 2, 19))  # extra days 20 to 22 February
    assert await _reminded(databases, user_id, date(2027, 2, 20)) == [ReminderKind.EXTRA_DAY]


async def test_a_match_stored_while_plans_were_off_still_leaves_the_extra_days(
    databases: Databases,
) -> None:
    user_id = await _cut_on(databases, date(2026, 12, 1))
    first = await _on(databases, user_id, STARTS_ON)
    assert first.reason == "grace" and first.ends_on == date(2027, 1, 31)
    assert first.unpaid is not None and first.unpaid.frozen_on == date(2027, 2, 4)
    assert await _reminded(databases, user_id, STARTS_ON) == [ReminderKind.EXTRA_DAY]
