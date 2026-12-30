"""The deletion days Yosan's database says reached someone (D160), for the chats' tests."""

import uuid
from datetime import date

from sqlalchemy import select

from ava.content.unpaid_tables import deletion_days_told

from ..conftest import Databases


async def days_told_to(databases: Databases, user_id: uuid.UUID) -> list[date]:
    async with databases.owner.connect() as connection:
        rows = await connection.scalars(
            select(deletion_days_told.c.named_day).where(deletion_days_told.c.user_id == user_id)
        )
        return list(rows)
