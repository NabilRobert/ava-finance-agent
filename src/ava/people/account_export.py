"""A person's account in their export (D144): `akun.csv`, with their Yosan username only.

Their Telegram name and @username are Telegram's, and the agreement shows who they are, so
neither is repeated here.
"""

import csv
import io
import uuid
from typing import Final

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.tables import users

ACCOUNT_FILE: Final = "akun.csv"
HEADER: Final = ("yosan_username",)


async def account_file(connection: AsyncConnection, user_id: uuid.UUID) -> str | None:
    """The CSV; None while they have no username. A username starts with a letter, so it
    needs no spreadsheet's formula guard."""
    username = await connection.scalar(
        select(users.c.yosan_username).where(users.c.user_id == user_id)
    )
    if username is None:
        return None
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(HEADER)
    writer.writerow((username,))
    return output.getvalue()
