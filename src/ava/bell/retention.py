"""The bell doesn't grow for ever (D142): `ava purge` drops old notices every night, and an
announcement's chat deliveries a year after it was published.

A read notice has done its job; an unread one is kept longer in case the person comes back,
but not for ever. The announcements themselves stay, as the admin's record of what was said.
"""

from datetime import datetime, timedelta
from typing import Final

from sqlalchemy import delete, or_, select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.bell_tables import announcement_deliveries, announcements, person_notices

READ_NOTICE_RETENTION: Final = timedelta(days=90)
NOTICE_RETENTION: Final = timedelta(days=365)  # read or not
DELIVERY_RETENTION: Final = timedelta(days=365)  # after the announcement was published


async def forget_old_notices(connection: AsyncConnection, now: datetime) -> int:
    """How many notices it removed: read ones after 90 days, every one after a year."""
    removed = await connection.execute(
        delete(person_notices).where(
            or_(
                person_notices.c.read_at < now - READ_NOTICE_RETENTION,
                person_notices.c.created_at < now - NOTICE_RETENTION,
            )
        )
    )
    return removed.rowcount


async def forget_old_deliveries(connection: AsyncConnection, now: datetime) -> int:
    """How many delivery rows it removed: those of announcements published over a year ago."""
    old = select(announcements.c.announcement_id).where(
        announcements.c.published_at < now - DELIVERY_RETENTION
    )
    removed = await connection.execute(
        delete(announcement_deliveries).where(announcement_deliveries.c.announcement_id.in_(old))
    )
    return removed.rowcount
