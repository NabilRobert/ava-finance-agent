"""A wrong AVA_PLANS_START_ON deletes nobody (D160).

Every unpaid day is counted from the day plans started, so a mistyped or changed setting
would make people overdue at once. The daily job therefore keeps the day it works with in the
database (`kept_start_day`):

- while that day is still ahead, the setting may move to today or later, or be emptied, and the
  job follows. A day already past is taken for a typing mistake;
- once it has passed, the setting has to say the same day, also after it was emptied for a
  while;
- a day long past that the job never saw coming, such as a mistyped year, isn't believed.

While the setting is wrong no account is deleted, and the admin is told once what to put back.
A job that first sees the day more than SEEN_LATE_AT_MOST after it doubts the right day too:
the row is then set by hand (docs/deploy.md, Plans). Freezing isn't covered: putting the day
back undoes it.
"""

from collections.abc import Callable
from datetime import date, datetime, timedelta
from typing import Final
from zoneinfo import ZoneInfo

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from ava.content.unpaid_tables import kept_start_day
from ava.people.default_zone import DEFAULT_TIME_ZONE
from ava.plans.unpaid import FROZEN_FOR, GRACE_DAYS

# How long ago a day may have passed when the job first sees it: the extra days and the frozen
# days. No account can be due sooner than that after plans start: a free month comes before
# them, and for someone who used theirs before, at least the day before the start. So a day
# first seen within it makes nobody overdue at once.
SEEN_LATE_AT_MOST: Final = timedelta(days=GRACE_DAYS) + FROZEN_FOR


def changed_day_alert(kept: date, setting: date) -> str:
    return (
        f"⚠️ Yosan knows {kept} as the day plans start, but AVA_PLANS_START_ON now says"
        f" {setting}. No account is deleted for not paying until it says {kept} again. If"
        f" {setting} is the right day after all, set the row in kept_start_day to it by hand"
        " instead, with the owner's login: docs/deploy.md, Plans, has the command."
    )


def unbelievable_day_alert(setting: date) -> str:
    return (
        f"⚠️ AVA_PLANS_START_ON says {setting}, a day that was long past when Yosan first saw it."
        " No account is deleted for not paying for now. If the day is wrong, correct it. If it is"
        " right, set the row in kept_start_day to it by hand, with the owner's login:"
        " docs/deploy.md, Plans, has the command."
    )


async def is_start_day_right(
    owner_engine: AsyncEngine, setting: date | None, now: datetime, send: Callable[[str], None]
) -> bool:
    """Whether accounts may be deleted by this start day; keeps it if it is a new one. False
    while plans are off (`setting` None). The admin is told in the transaction that notes it,
    so a message that fails to go out is tried again the next day."""
    today = now.astimezone(ZoneInfo(DEFAULT_TIME_ZONE)).date()
    async with owner_engine.begin() as connection:
        found = (await connection.execute(select(kept_start_day))).one_or_none()
        kept: date | None = None if found is None else found.day
        have_plans_started = kept is not None and kept <= today
        if setting is None:
            if not have_plans_started:  # put off: the next day set is a new one
                await connection.execute(delete(kept_start_day))
            return False
        # Only a first day may be seen late: one that replaces a day still ahead is a mistake.
        earliest = today - SEEN_LATE_AT_MOST if kept is None else today
        may_be_new = not have_plans_started and setting >= earliest
        if setting == kept or may_be_new:
            await _keep(connection, setting, wrong_day=None)
            return True
        if found is None or found.told_about != setting:
            await _keep(connection, kept, wrong_day=setting)
            send(
                unbelievable_day_alert(setting)
                if kept is None
                else changed_day_alert(kept, setting)
            )
        return False


async def _keep(connection: AsyncConnection, day: date | None, *, wrong_day: date | None) -> None:
    new = insert(kept_start_day).values(is_kept=True, day=day, told_about=wrong_day)
    await connection.execute(
        new.on_conflict_do_update(
            index_elements=[kept_start_day.c.is_kept],
            set_={"day": new.excluded.day, "told_about": new.excluded.told_about},
        )
    )
