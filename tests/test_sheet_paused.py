"""A paused sheet (Google refused Yosan's own request, src/ava/sheet/update.py): Yosan stops
writing it, Perbarui sekarang says so, and 🔁 Coba lagi tries one write at once, bringing it
back or leaving it paused (src/ava/sheet/retry.py)."""

import uuid
from datetime import UTC, datetime

import httpx

from ava.api.sheet_manage import PAUSED
from ava.content.sheet_tables import sheet_connections
from ava.sheet.google import SheetsErrorKind
from ava.sheet.render import render_parts
from ava.sheet.update import Outcome, update_sheet
from tests.conftest import Databases
from tests.support.sheet_api_client import (
    CALLER,
    agreed_person,
    connect,
    services_like,
    sheet_client,
    sheet_path,
)
from tests.support.sheet_fakes import FakeSheets


async def test_refresh_on_a_paused_sheet_says_its_paused(databases: Databases) -> None:
    sheets = FakeSheets()
    async with sheet_client(databases.app, sheets) as client:
        user_id = await agreed_person(databases, client)
        await connect(client, sheets, user_id)
        async with databases.owner.begin() as connection:
            await connection.execute(sheet_connections.update().values(status="paused"))
        answer = await client.post(sheet_path(user_id, "/refresh"), headers=CALLER)
    assert (answer.status_code, answer.json()["detail"]) == (409, PAUSED)


async def _paused(databases: Databases, client: httpx.AsyncClient, sheets: FakeSheets) -> uuid.UUID:
    """Google refuses Yosan's own request once (a 400): the queue pauses the sheet."""
    user_id = await agreed_person(databases, client)
    assert await connect(client, sheets, user_id) == "connected"
    sheets.fail_on("batch_update", SheetsErrorKind.REJECTED)
    outcome = await update_sheet(
        databases.app, services_like(sheets), user_id, datetime.now(UTC), render_parts
    )
    assert outcome == Outcome.PAUSED
    return user_id


async def test_coba_lagi_on_a_paused_sheet_writes_at_once_and_brings_it_back(
    databases: Databases,
) -> None:
    sheets = FakeSheets()
    async with sheet_client(databases.app, sheets) as client:
        user_id = await _paused(databases, client, sheets)
        answer = await client.post(sheet_path(user_id, "/retry"), headers=CALLER)
        read = (await client.get(sheet_path(user_id), headers=CALLER)).json()
    assert answer.json() == {"status": "connected"}
    assert read["connection"]["status"] == "connected"


async def test_coba_lagi_on_a_sheet_google_still_refuses_leaves_it_paused(
    databases: Databases,
) -> None:
    sheets = FakeSheets()
    async with sheet_client(databases.app, sheets) as client:
        user_id = await _paused(databases, client, sheets)
        sheets.fail_on("batch_update", SheetsErrorKind.REJECTED)
        answer = await client.post(sheet_path(user_id, "/retry"), headers=CALLER)
        read = (await client.get(sheet_path(user_id), headers=CALLER)).json()
    assert answer.json() == {"status": "paused"}
    assert read["connection"]["status"] == "paused"
