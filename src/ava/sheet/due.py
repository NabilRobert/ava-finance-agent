"""Making a person's sheet due at a given time, from Python: on connecting, Perbarui
sekarang, and the price refresh's spread (design, section 3). Changes to what the tabs show
make it due by the database trigger instead (migration 0038's `mark_sheet_due`).

An earlier due time already waiting is kept, so this never delays an update. A failed
update is put off instead (`postpone`), later the more often it has failed.
"""

import uuid
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.sheet_tables import sheet_updates
from ava.content.tables import users

RETRY_SOON = timedelta(minutes=1)  # design, section 3: busy or Google's own error
RETRY_SLOWLY = timedelta(minutes=15)  # once it has failed this many times in a row:
FAILURES_BEFORE_SLOWING = 10


async def make_due(connection: AsyncConnection, user_id: uuid.UUID, at: datetime) -> None:
    added = insert(sheet_updates).values(user_id=user_id, due_at=at, first_change_at=at, tries=0)
    await connection.execute(
        added.on_conflict_do_update(
            index_elements=[sheet_updates.c.user_id],
            set_={"due_at": func.least(sheet_updates.c.due_at, added.excluded.due_at)},
        )
    )


async def postpone(
    connection: AsyncConnection, user_id: uuid.UUID, now: datetime, reason: str
) -> None:
    """Due again in a minute, or every 15 minutes after 10 failures in a row."""
    if await connection.scalar(select(users.c.user_id).where(users.c.user_id == user_id)) is None:
        return  # the account was deleted during the write: there's no sheet left to update
    found = await connection.execute(
        select(sheet_updates.c.tries, sheet_updates.c.failing_since).where(
            sheet_updates.c.user_id == user_id
        )
    )
    row = found.first()
    tries = 1 if row is None else row.tries + 1
    wait = RETRY_SLOWLY if tries >= FAILURES_BEFORE_SLOWING else RETRY_SOON
    failing_since = now if row is None or row.failing_since is None else row.failing_since
    values = {
        "due_at": now + wait,
        "tries": tries,
        "failing_since": failing_since,
        "last_error": reason,
    }
    added = insert(sheet_updates).values(user_id=user_id, first_change_at=now, **values)
    await connection.execute(
        added.on_conflict_do_update(index_elements=[sheet_updates.c.user_id], set_=values)
    )
