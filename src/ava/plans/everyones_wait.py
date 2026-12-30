"""When the wait before a deletion last started over for everyone (D160): no day told before
that counts, so each person is warned again first. One row, for two reasons:

- **Plans came on again.** While they are off, or the start day is another than the one the
  deletion job knows, nobody is asked to pay and everyone is told so (bug 283). A setting
  leaves no trace of its own, so what it was is kept here.
- **A backup was restored.** A payment or a pause from after the backup is gone from it, and
  the old warning is not: the job would delete somebody who paid (bug 293).
  `ava deletions-reapply --yes` starts the wait over, and a restore is also noticed without it:
  the row keeps which database it was written in (`_THIS_DATABASE`).

Yosan's API looks when it starts, and the deletion job at each run before it decides.
"""

import logging
from datetime import date, datetime
from typing import Final
from zoneinfo import ZoneInfo

from sqlalchemy import TextClause, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.unpaid_tables import everyones_wait, kept_start_day
from ava.people.default_zone import DEFAULT_TIME_ZONE

log: Final = logging.getLogger(__name__)
_ROW: Final = everyones_wait.c

# The Postgres server's own id with this table's. pg_restore makes the table anew, so its id is
# another one, while the row it brings back still has the old one. Cleaning up or upgrading
# Yosan changes neither. Null: there is no such table yet.
_THIS_DATABASE: Final[TextClause] = text(
    "SELECT (SELECT system_identifier FROM pg_control_system()) || ':' ||"
    " to_regclass('everyones_wait')::oid"
)


async def note_restarts(connection: AsyncConnection, starts_on: date | None, now: datetime) -> None:
    """Starts everyone's wait over if plans came on again or a backup was restored since the
    last look. `starts_on` is AVA_PLANS_START_ON; None: plans are off."""
    this_database = await connection.scalar(_THIS_DATABASE)
    are_plans_off = await _are_plans_off(connection, starts_on, now)
    before = (await connection.execute(select(everyones_wait).with_for_update())).one_or_none()
    noted: dict[str, object] = {"are_plans_off": are_plans_off, "written_in": this_database}
    if before is not None:  # a first look starts nothing over
        is_restored = before.written_in != this_database
        if is_restored:
            log.warning("a backup was restored: everyone's wait before a deletion starts over")
        if is_restored or (before.are_plans_off and not are_plans_off):
            noted["started_over_at"] = now
    await _keep(connection, noted, noted)


async def start_everyones_wait_over(connection: AsyncConnection, now: datetime) -> None:
    """After a restore, whether or not plans are on. A backup from before the deletion was built
    has no such table: nobody was warned then, so there is nothing to start over."""
    this_database = await connection.scalar(_THIS_DATABASE)
    if this_database is None:
        return
    noted: dict[str, object] = {"started_over_at": now, "written_in": this_database}
    # With no row yet, whether plans are off is noted at the next look.
    await _keep(connection, {"are_plans_off": False, **noted}, noted)


async def everyones_wait_started_over_at(connection: AsyncConnection) -> datetime | None:
    """None: it never did."""
    return await connection.scalar(select(_ROW.started_over_at))


async def _are_plans_off(
    connection: AsyncConnection, starts_on: date | None, now: datetime
) -> bool:
    kept = await connection.scalar(select(kept_start_day.c.day))
    today = now.astimezone(ZoneInfo(DEFAULT_TIME_ZONE)).date()
    is_another_day = kept is not None and kept <= today and starts_on != kept
    return starts_on is None or is_another_day


async def _keep(
    connection: AsyncConnection, first: dict[str, object], change: dict[str, object]
) -> None:
    """Writes the one row: `first` when there is none yet, else only what `change` names."""
    await connection.execute(
        insert(everyones_wait)
        .values(is_kept=True, **first)
        .on_conflict_do_update(index_elements=[_ROW.is_kept], set_=change)
    )
