"""The "stopped" line (src/ava/sheet/stopped.py): written once on the sheet Yosan stops
updating, on Putuskan and on the old sheet after Ganti sheet, in the sheet's language and the
person's time zone, on the tabs still there. A write landing after it is
tests/ava/sheet/test_sheet_races.py's."""

import uuid
from datetime import UTC, datetime

import httpx
from sqlalchemy import select

from ava.content.sheet_tables import SheetLanguage, sheet_connections
from ava.sheet.render import render_parts
from ava.sheet.stopped import StoppedSheet, stopped_requests
from ava.sheet.update import update_sheet
from tests.conftest import Databases
from tests.support.sheet_api_client import (
    CALLER,
    SHEET_ID,
    SHEET_OFF,
    agreed_person,
    connect,
    services_like,
    sheet_client,
    sheet_path,
)
from tests.support.sheet_fakes import FakeSheets
from tests.support.sheet_json import int_at

NEW_SHEET_ID = "1ANewEmptySheet_abcdefghijklmnopqrstuvwxyz0"
ENTRIES_ON = {"is_on": True, "notice_version": 1, "channel": "web"}
ENTRIES_OFF = {**ENTRIES_ON, "is_on": False}
STOPPED = "berhenti memperbarui sheet"


async def _connected(
    databases: Databases, client: httpx.AsyncClient, sheets: FakeSheets
) -> uuid.UUID:
    user_id = await agreed_person(databases, client)
    assert await connect(client, sheets, user_id) == "connected"
    return user_id


async def test_putuskan_writes_the_stopped_line_on_the_sheet(databases: Databases) -> None:
    sheets = FakeSheets()
    async with sheet_client(databases.app, sheets) as client:
        user_id = await _connected(databases, client, sheets)
        before = len(sheets.sheets[SHEET_ID].batches)
        await client.post(sheet_path(user_id, "/choice"), json=SHEET_OFF, headers=CALLER)
    last = sheets.sheets[SHEET_ID].batches[-1]
    assert len(sheets.sheets[SHEET_ID].batches) == before + 1
    assert "berhenti memperbarui" in str(last)


async def test_ganti_sheet_writes_the_stopped_line_on_the_old_sheet_only(
    databases: Databases,
) -> None:
    sheets = FakeSheets()
    async with sheet_client(databases.app, sheets) as client:
        user_id = await _connected(databases, client, sheets)
        assert await connect(client, sheets, user_id, NEW_SHEET_ID) == "connected"
        read = (await client.get(sheet_path(user_id), headers=CALLER)).json()
    assert "berhenti memperbarui" in str(sheets.sheets[SHEET_ID].batches[-1])
    assert "berhenti memperbarui" not in str(sheets.sheets[NEW_SHEET_ID].batches)
    assert NEW_SHEET_ID in read["connection"]["link"]


def test_the_stopped_line_follows_the_sheets_language_and_time_zone() -> None:
    sheet = StoppedSheet(SHEET_ID, (1, 2), SheetLanguage.JA, "Asia/Tokyo")
    late_evening_in_jakarta = datetime(2026, 12, 14, 16, 30, tzinfo=UTC)  # 15 Dec in Tokyo
    requests = stopped_requests(sheet, late_evening_in_jakarta)
    assert [int_at(request, "updateCells", "start", "sheetId") for request in requests] == [1, 2]
    assert "2026年12月15日" in str(requests[0])


async def _write(databases: Databases, sheets: FakeSheets, user_id: uuid.UUID) -> None:
    services = services_like(sheets)
    await update_sheet(databases.app, services, user_id, datetime.now(UTC), render_parts)


async def _catatan_written_then_off(
    databases: Databases, client: httpx.AsyncClient, sheets: FakeSheets
) -> uuid.UUID:
    user_id = await _connected(databases, client, sheets)
    await client.post(sheet_path(user_id, "/entries"), json=ENTRIES_ON, headers=CALLER)
    await _write(databases, sheets, user_id)
    await client.post(sheet_path(user_id, "/entries"), json=ENTRIES_OFF, headers=CALLER)
    return user_id


def _tabs_given_the_line(sheets: FakeSheets, sheet_id: str) -> set[int]:
    last = sheets.sheets[sheet_id].batches[-1]
    assert STOPPED in str(last)
    return {int_at(request, "updateCells", "start", "sheetId") for request in last}


async def test_tabs_the_person_deleted_dont_cost_the_others_their_line(
    databases: Databases,
) -> None:
    sheets = FakeSheets()
    async with sheet_client(databases.app, sheets) as client:
        user_id = await _catatan_written_then_off(databases, client, sheets)
        sheet = sheets.sheets[SHEET_ID]
        sheet.tabs = sheet.tabs[:2]  # the person deletes the two Catatan tabs left behind
        await client.post(sheet_path(user_id, "/choice"), json=SHEET_OFF, headers=CALLER)
    assert _tabs_given_the_line(sheets, SHEET_ID) == {tab.tab_id for tab in sheet.tabs}


async def test_after_ganti_sheet_putuskan_writes_the_line_on_the_new_sheet(
    databases: Databases,
) -> None:
    sheets = FakeSheets()
    async with sheet_client(databases.app, sheets) as client:
        user_id = await _catatan_written_then_off(databases, client, sheets)
        assert await connect(client, sheets, user_id, NEW_SHEET_ID) == "connected"
        await _write(databases, sheets, user_id)
        await client.post(sheet_path(user_id, "/choice"), json=SHEET_OFF, headers=CALLER)
    new_tabs = {tab.tab_id for tab in sheets.sheets[NEW_SHEET_ID].tabs}
    assert _tabs_given_the_line(sheets, NEW_SHEET_ID) == new_tabs


async def test_ganti_sheet_forgets_the_old_sheets_catatan_tabs(databases: Databases) -> None:
    sheets = FakeSheets()
    async with sheet_client(databases.app, sheets) as client:
        user_id = await _catatan_written_then_off(databases, client, sheets)
        assert await connect(client, sheets, user_id, NEW_SHEET_ID) == "connected"
    async with databases.owner.connect() as connection:
        row = (await connection.execute(select(sheet_connections))).mappings().one()
    catatan = (row["entries_tab_id"], row["monthly_tab_id"], row["entries_written_hash"])
    assert catatan == (None, None, None)
