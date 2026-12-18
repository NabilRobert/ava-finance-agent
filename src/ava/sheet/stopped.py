"""The "stopped" line (design, section 4): when a person disconnects their sheet or replaces
it ("Putuskan", "Ganti sheet"), Yosan writes one last line on the old sheet, "Yosan berhenti
memperbarui sheet ini pada 14 Des 2026", over the update time of each of its tabs.
Switching only the Catatan tabs off (sheet 2.1) writes their own line on those two. That way old
numbers aren't taken for current ones. Everything else on the sheet stays as it was: it's
the person's.

The connection is read (`stopped_sheet`) before its rows are deleted or replaced, and the
line is written after the transaction, so Google is never called while the database waits.
The write is best effort: a sheet already lost or unshared can't take it, and nothing more
can be done for it. Only the outcome and Google's error kind are logged, never the sheet's id.
The tabs are read first and the line goes only on those still there: Google refuses a whole
batch that names a missing tab, so one tab the person deleted (or the Catatan ids a new
sheet doesn't have) would cost every tab its line.
"""

import logging
import uuid
from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.sheet_tables import SheetLanguage, sheet_connections
from ava.content.tables import users
from ava.sheet.google import SheetsClient, SheetsError
from ava.sheet.render.cells import Cell, Request, write
from ava.sheet.render.entry_words import ENTRY_WORDS
from ava.sheet.render.page import TITLE_COLUMN
from ava.sheet.render.view import SheetView
from ava.sheet.render.words import WORDS
from ava.sheet.restored_tabs import our_tabs
from ava.sheet.sealing import open_sheet_id
from ava.telemetry import tracer

UPDATE_TIME_ROW = 1  # row 2 of both tabs: "Diperbarui oleh Yosan: …" (render/page.py)

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class StoppedSheet:
    sheet_id: str
    tab_ids: tuple[int, ...]  # Yosan's tabs in the sheet: Ringkasan first
    language: SheetLanguage
    time_zone: str
    # Only the Catatan tabs were switched off (sheet 2.1): their own line, "… catatan ini …".
    is_entries_only: bool = False


async def stopped_sheet(
    connection: AsyncConnection, master_key: bytes, user_id: uuid.UUID
) -> StoppedSheet | None:
    """The person's sheet as it is now, in their scope; None when none is connected."""
    found = await connection.execute(
        select(sheet_connections, users.c.time_zone)
        .join(users, users.c.user_id == sheet_connections.c.user_id)
        .where(sheet_connections.c.user_id == user_id)
    )
    row = found.mappings().first()
    if row is None:
        return None
    sheet_id = await open_sheet_id(connection, master_key, user_id, row["sealed_sheet_id"])
    entries_tabs = (row["entries_tab_id"], row["monthly_tab_id"])
    return StoppedSheet(
        sheet_id=sheet_id,
        tab_ids=(
            row["summary_tab_id"],
            row["holdings_tab_id"],
            *(tab_id for tab_id in entries_tabs if tab_id is not None),
        ),
        language=SheetLanguage(row["language"]),
        time_zone=row["time_zone"],
    )


class LateStop(StrEnum):
    """What was switched off while a queue write was on its way to Google (update.py): its
    stopped line now lies under that write, so it goes on again."""

    SHEET = "sheet"  # Putuskan or Ganti sheet: every tab
    ENTRIES = "entries"  # only the Catatan tabs


def late_stopped_sheet(sheet_id: str, view: SheetView, late: LateStop) -> StoppedSheet:
    """The tabs the late write covered, as drawn: all of Yosan's, or the Catatan pair."""
    if late == LateStop.ENTRIES and view.entries is not None:
        tab_ids = (view.entries.entries_tab_id, view.entries.monthly_tab_id)
        return StoppedSheet(sheet_id, tab_ids, view.language, view.time_zone, True)
    tab_ids = tuple(tab_id for _, tab_id in our_tabs(view))
    return StoppedSheet(sheet_id, tab_ids, view.language, view.time_zone)


def stopped_requests(sheet: StoppedSheet, now: datetime) -> list[Request]:
    """The line, in the sheet's language and the person's time zone, on each tab."""
    words = WORDS[sheet.language]
    local = now.astimezone(ZoneInfo(sheet.time_zone))
    template = ENTRY_WORDS[sheet.language].stopped if sheet.is_entries_only else words.stopped
    line = template.format(day=local.day, month=words.months[local.month - 1], year=local.year)
    return [
        write(tab_id, UPDATE_TIME_ROW, TITLE_COLUMN, [[Cell(line)]]) for tab_id in sheet.tab_ids
    ]


async def _still_there(sheets: SheetsClient, sheet: StoppedSheet) -> StoppedSheet:
    present = {tab.tab_id for tab in (await sheets.read_spreadsheet(sheet.sheet_id)).tabs}
    kept = tuple(tab_id for tab_id in sheet.tab_ids if tab_id in present)
    return replace(sheet, tab_ids=kept)


async def write_stopped_line(sheets: SheetsClient, sheet: StoppedSheet, now: datetime) -> bool:
    """True when Google took the line; False when the sheet couldn't be written or none of
    the tabs is left to take it."""
    with tracer.start_as_current_span("sheet.stopped") as span:
        try:
            sheet = await _still_there(sheets, sheet)
            if not sheet.tab_ids:
                span.set_attribute("sheet.outcome", "no_tabs")
                return False
            await sheets.batch_update(sheet.sheet_id, stopped_requests(sheet, now))
        except SheetsError as error:
            log.info("sheet stopped line not written: %s", error.kind)
            span.set_attribute("sheet.outcome", f"refused:{error.kind}")
            return False
        span.set_attribute("sheet.outcome", "written")
        return True
