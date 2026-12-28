"""The bell doesn't grow for ever (D142): `ava purge` drops old notices every night.

A read notice has done its job; an unread one is kept longer in case the person comes back,
but not for ever.
"""

from datetime import datetime, timedelta
from typing import Final

from sqlalchemy import delete, or_
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.bell_tables import person_notices

READ_NOTICE_RETENTION: Final = timedelta(days=90)
NOTICE_RETENTION: Final = timedelta(days=365)  # read or not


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
