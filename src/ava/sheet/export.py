"""The Google Sheet's line in a person's export (design, section 4): the connected sheet's
status, link and since when, so the ZIP says where else their numbers are written. With
no sheet connected there is no file. The link is unsealed with the person's key, as on the
sheet page."""

import csv
import io
import uuid
from typing import Final

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.sheet_tables import sheet_connections
from ava.sheet.link import sheet_link
from ava.sheet.sealing import open_sheet_id

SHEET_FILE: Final = "google-sheet.csv"
HEADER: Final = ("status", "link", "connected_at")


async def sheet_file(
    connection: AsyncConnection, master_key: bytes, user_id: uuid.UUID
) -> str | None:
    """The file's text: one row with the status (connected, paused or lost), the sheet's
    link and since when; None when no sheet is connected."""
    found = await connection.execute(
        select(
            sheet_connections.c.status,
            sheet_connections.c.sealed_sheet_id,
            sheet_connections.c.connected_at,
        ).where(sheet_connections.c.user_id == user_id)
    )
    row = found.first()
    if row is None:
        return None
    sheet_id = await open_sheet_id(connection, master_key, user_id, row.sealed_sheet_id)
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(HEADER)
    writer.writerow((str(row.status), sheet_link(sheet_id), row.connected_at.isoformat()))
    return output.getvalue()
