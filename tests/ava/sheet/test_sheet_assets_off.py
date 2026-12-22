"""The sheet needs assets on, so it goes off with them (design, section 4): by the Assets
switch or by asking for the holdings' deletion (D57). Writes stop, the "stopped" line is
written, and an "off" is recorded, so a restore keeps it off too
(src/ava/sheet/switch_off.py). The export says whether a sheet is connected
(src/ava/sheet/export.py)."""

import csv
import io
import uuid
import zipfile

import httpx
from sqlalchemy import select

from ava.content.asset_tables import feature_choices
from ava.content.sheet_tables import sheet_connections
from ava.metadata.vocabulary import Feature
from ava.sheet.export import SHEET_FILE
from tests.conftest import Databases
from tests.support.sheet_api_client import (
    CALLER,
    SHEET_ID,
    agreed_person,
    connect,
    count_rows,
    sheet_client,
)
from tests.support.sheet_fakes import FakeSheets

ASSETS_OFF = {"is_on": False, "notice_version": 1, "channel": "web"}
STOPPED = "berhenti memperbarui"


async def _connected(
    databases: Databases, client: httpx.AsyncClient, sheets: FakeSheets
) -> uuid.UUID:
    user_id = await agreed_person(databases, client)
    assert await connect(client, sheets, user_id) == "connected"
    return user_id


async def _sheet_is_on(databases: Databases, user_id: uuid.UUID) -> bool:
    async with databases.owner.connect() as connection:
        return bool(
            await connection.scalar(
                select(feature_choices.c.is_on)
                .where(
                    feature_choices.c.user_id == user_id,
                    feature_choices.c.feature == Feature.GOOGLE_SHEET,
                )
                .order_by(feature_choices.c.chosen_at.desc())
                .limit(1)
            )
        )


async def test_switching_assets_off_disconnects_the_sheet(databases: Databases) -> None:
    sheets = FakeSheets()
    async with sheet_client(databases.app, sheets) as client:
        user_id = await _connected(databases, client, sheets)
        path = f"/v1/people/{user_id}/assets"
        await client.post(path, json=ASSETS_OFF, headers=CALLER)
    assert await count_rows(databases, sheet_connections) == 0
    assert not await _sheet_is_on(databases, user_id)
    assert STOPPED in str(sheets.sheets[SHEET_ID].batches[-1])


async def test_asking_for_the_holdings_deletion_disconnects_the_sheet(
    databases: Databases,
) -> None:
    sheets = FakeSheets()
    async with sheet_client(databases.app, sheets) as client:
        user_id = await _connected(databases, client, sheets)
        await client.post(f"/v1/people/{user_id}/holdings/deletion", headers=CALLER)
    assert await count_rows(databases, sheet_connections) == 0
    assert not await _sheet_is_on(databases, user_id)


async def _export(client: httpx.AsyncClient, user_id: uuid.UUID) -> zipfile.ZipFile:
    answer = await client.get("/v1/exports", params={"user_id": str(user_id)}, headers=CALLER)
    return zipfile.ZipFile(io.BytesIO(answer.content))


async def test_the_export_says_which_sheet_is_connected_and_since_when(
    databases: Databases,
) -> None:
    sheets = FakeSheets()
    async with sheet_client(databases.app, sheets) as client:
        user_id = await _connected(databases, client, sheets)
        archive = await _export(client, user_id)
    [row] = list(csv.DictReader(io.StringIO(archive.read(SHEET_FILE).decode())))
    assert row["status"] == "connected"
    assert SHEET_ID in row["link"]
    assert row["connected_at"]


async def test_the_export_has_no_sheet_file_when_none_is_connected(databases: Databases) -> None:
    async with sheet_client(databases.app, FakeSheets()) as client:
        user_id = await agreed_person(databases, client)
        archive = await _export(client, user_id)
    assert SHEET_FILE not in archive.namelist()
