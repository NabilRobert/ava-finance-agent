"""When plans were last switched on again (D160), so no deletion warned of before that counts.

While plans are off, or the start day is another than the one the deletion job knows, nobody
is asked to pay and everyone is told so. Someone warned before must hear it again, or the first
night after the switch would delete them (bug 283). A setting leaves no trace of its own, so
Yosan's API notes it when it starts, and the deletion job at each run before it decides.
"""

from datetime import date, datetime
from typing import Final
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.unpaid_tables import kept_start_day, plans_switch
from ava.people.default_zone import DEFAULT_TIME_ZONE

_THE_ROW: Final = {"is_kept": True}


async def note_plans_switch(
    connection: AsyncConnection, starts_on: date | None, now: datetime
) -> None:
    """`starts_on` is AVA_PLANS_START_ON; None: plans are off."""
    kept = await connection.scalar(select(kept_start_day.c.day))
    today = now.astimezone(ZoneInfo(DEFAULT_TIME_ZONE)).date()
    is_another_day = kept is not None and kept <= today and starts_on != kept
    is_off = starts_on is None or is_another_day
    was_off = await connection.scalar(select(plans_switch.c.is_off).with_for_update())
    if is_off == bool(was_off):  # None, never noted, is on: a first start voids nothing
        return
    # Kept while off too: the last time they came on again stays true.
    noted = {"is_off": is_off} if is_off else {"is_off": is_off, "on_again_at": now}
    await connection.execute(
        insert(plans_switch)
        .values(**_THE_ROW, **noted)
        .on_conflict_do_update(index_elements=[plans_switch.c.is_kept], set_=noted)
    )


async def plans_on_again_at(connection: AsyncConnection) -> datetime | None:
    """None: they were never off since they were first on."""
    return await connection.scalar(select(plans_switch.c.on_again_at))
