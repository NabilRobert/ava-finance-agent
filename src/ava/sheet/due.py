"""Making a person's sheet due at a given time, from Python: on connecting, Perbarui
sekarang, and the price refresh's spread (design, section 3). Changes to what the tabs show
make it due by the database trigger instead (migration 0038's `mark_sheet_due`).

An earlier due time already waiting is kept, so this never delays an update.
"""

import uuid
from datetime import datetime

from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.sheet_tables import sheet_updates


async def make_due(connection: AsyncConnection, user_id: uuid.UUID, at: datetime) -> None:
    added = insert(sheet_updates).values(user_id=user_id, due_at=at, first_change_at=at, tries=0)
    await connection.execute(
        added.on_conflict_do_update(
            index_elements=[sheet_updates.c.user_id],
            set_={"due_at": func.least(sheet_updates.c.due_at, added.excluded.due_at)},
        )
    )
