"""A person's account in their export (D144): `akun.csv`, with their Yosan username and
the contact number they gave (D153).

Their Telegram name and @username are Telegram's, and the agreement shows who they are, so
neither is repeated here.
"""

import csv
import io
import uuid
from typing import Final

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.contact_tables import contact_numbers
from ava.content.tables import users
from ava.spreadsheet_text import safe_for_spreadsheets

ACCOUNT_FILE: Final = "akun.csv"
HEADER: Final = ("yosan_username", "contact_number")


async def account_file(connection: AsyncConnection, user_id: uuid.UUID) -> str | None:
    """The CSV; None while they have neither. A username starts with a letter, so only the
    number needs the spreadsheet's formula guard."""
    row = (
        await connection.execute(
            select(users.c.yosan_username, contact_numbers.c.number)
            .outerjoin(contact_numbers, contact_numbers.c.user_id == users.c.user_id)
            .where(users.c.user_id == user_id)
        )
    ).first()
    if row is None or (row.yosan_username is None and row.number is None):
        return None
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(HEADER)
    writer.writerow((row.yosan_username or "", safe_for_spreadsheets(row.number or "")))
    return output.getvalue()
