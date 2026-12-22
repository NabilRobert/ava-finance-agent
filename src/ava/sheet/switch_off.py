"""Switching the Google Sheet off (design, section 4), one way for every caller: the sheet's
own switch (Putuskan), and assets going off, which the sheet needs on, by the Assets switch
or by asking for the holdings' deletion (D57).

Writes stop at once: the connection, its queue row and codes go, the Catatan tabs end with
it (sheet 2.1), and an "off" is recorded, which also puts it on the deletion list
(restore.py). The "stopped" line is written to the sheet after the transaction commits, by
the caller (`write_stopped_line`), since it calls Google.
"""

import uuid
from datetime import UTC, datetime

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.feature_choice import Choice, save_choice
from ava.holdings.worth_store import is_switched_on
from ava.metadata.vocabulary import AgreementChannel, Feature
from ava.notices.sheet import NOTICE_VERSION
from ava.notices.sheet_entries import NOTICE_VERSION as ENTRIES_NOTICE_VERSION
from ava.sheet.restore import SHEET_TABLES
from ava.sheet.services import SheetServices
from ava.sheet.stopped import StoppedSheet, stopped_sheet


async def disconnect(
    connection: AsyncConnection,
    services: SheetServices | None,
    user_id: uuid.UUID,
    channel: AgreementChannel,
) -> StoppedSheet | None:
    """Removes the connection and ends the Catatan tabs; the sheet as it was, for its
    "stopped" line, or None when none was connected or the key is off."""
    stopped = None
    if services is not None:
        stopped = await stopped_sheet(connection, services.master_key, user_id)
    for table in SHEET_TABLES:
        await connection.execute(delete(table).where(table.c.user_id == user_id))
    if await is_switched_on(connection, user_id, Feature.GOOGLE_SHEET_ENTRIES):
        off = Choice(Feature.GOOGLE_SHEET_ENTRIES, False, ENTRIES_NOTICE_VERSION, channel)
        await save_choice(connection, user_id, off, datetime.now(UTC))
    return stopped


async def switch_sheet_off_with_assets(
    connection: AsyncConnection,
    services: SheetServices | None,
    user_id: uuid.UUID,
    channel: AgreementChannel,
) -> StoppedSheet | None:
    """Assets going off take the sheet with them, when it's on; None when it was off."""
    if not await is_switched_on(connection, user_id, Feature.GOOGLE_SHEET):
        return None
    stopped = await disconnect(connection, services, user_id, channel)
    off = Choice(Feature.GOOGLE_SHEET, False, NOTICE_VERSION, channel)
    await save_choice(connection, user_id, off, datetime.now(UTC))
    return stopped
