"""The sheet's routes (A6a): its own opt-in after assets, a code, a check, the connection read
back for the person alone, switching off, and 503 without a Google key."""

import base64
import re
import tempfile
import uuid
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import replace
from pathlib import Path

import httpx
import pytest
from sqlalchemy import Table, func, select
from sqlalchemy.ext.asyncio import AsyncEngine

from ava.api import create_app
from ava.content.asset_tables import feature_choices
from ava.content.sheet_tables import SheetTheme, sheet_connections, sheet_link_codes, sheet_updates
from ava.settings import AvaSettings
from ava.sheet.services import SheetServices
from ava.sheet_notice import NOTICE_VERSION, notice_text
from tests.ava_client import CALLER_KEY, MASTER_KEY, add_person
from tests.conftest import Databases
from tests.holding_api import SWITCH_ON
from tests.scripted_model import failing_model, services_with
from tests.sheet_fakes import SERVICE_ACCOUNT, TEMPLATE_ID, FakeSheets

CALLER = {"X-Caller-Key": CALLER_KEY}
SHEET_ID = "1PersonsOwnSheet_abcdefghijklmnopqrstuvwxyz"
SHEET_ON = {"is_on": True, "notice_version": NOTICE_VERSION, "channel": "web"}
SHEET_OFF = {**SHEET_ON, "is_on": False}


@asynccontextmanager
async def sheet_client(
    engine: AsyncEngine, sheets: FakeSheets | None
) -> AsyncGenerator[httpx.AsyncClient]:
    """Yosan's app with FakeSheets as Google, or with no Google key when `sheets` is None."""
    with tempfile.TemporaryDirectory() as scratch:
        settings = AvaSettings(
            caller_key=CALLER_KEY, master_key=MASTER_KEY, files_dir=Path(scratch)
        )
        app = create_app(settings, engine, services_with(failing_model()))
        services = None
        if sheets is not None:
            sheets.add_template()
            services = SheetServices(
                sheets, {SheetTheme.FF4: TEMPLATE_ID}, base64.b64decode(MASTER_KEY)
            )
        app.state.ava = replace(app.state.ava, sheet=services)
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://ava") as client:
            yield client


def _path(user_id: uuid.UUID, rest: str = "") -> str:
    return f"/v1/people/{user_id}/sheet{rest}"


async def _agreed_person(databases: Databases, client: httpx.AsyncClient) -> uuid.UUID:
    user_id = await add_person(databases.app)
    await client.post(f"/v1/people/{user_id}/assets", json=SWITCH_ON, headers=CALLER)
    await client.post(_path(user_id, "/choice"), json=SHEET_ON, headers=CALLER)
    return user_id


async def _connect(client: httpx.AsyncClient, sheets: FakeSheets, user_id: uuid.UUID) -> str:
    code = (await client.post(_path(user_id, "/code"), headers=CALLER)).json()["code"]
    sheets.add_sheet(SHEET_ID, a1=code)
    link = f"https://docs.google.com/spreadsheets/d/{SHEET_ID}/edit"
    answer = await client.post(_path(user_id, "/check"), json={"link": link}, headers=CALLER)
    return answer.json()["status"]


async def _count(databases: Databases, table: Table) -> int:
    async with databases.owner.connect() as connection:
        return await connection.scalar(select(func.count()).select_from(table)) or 0


@pytest.mark.parametrize("language", ["id", "en", "ja"])
def test_the_notice_has_the_same_sections_in_each_language(language: str) -> None:
    text = notice_text(language)  # pyright: ignore[reportArgumentType]
    indonesian = notice_text("id")
    assert len(re.findall(r"^## ", text, re.M)) == len(re.findall(r"^## ", indonesian, re.M))


async def test_switching_the_sheet_on_with_assets_off_is_refused(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with sheet_client(databases.app, FakeSheets()) as client:
        answer = await client.post(_path(user_id, "/choice"), json=SHEET_ON, headers=CALLER)
    assert (answer.status_code, answer.json()["reason"]) == (403, "assets_off")
    assert await _count(databases, feature_choices) == 0


async def test_switching_on_under_an_older_notice_is_refused(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    stale = {**SHEET_ON, "notice_version": NOTICE_VERSION + 1}
    async with sheet_client(databases.app, FakeSheets()) as client:
        await client.post(f"/v1/people/{user_id}/assets", json=SWITCH_ON, headers=CALLER)
        answer = await client.post(_path(user_id, "/choice"), json=stale, headers=CALLER)
    assert (answer.status_code, await _count(databases, feature_choices)) == (409, 1)


async def test_a_notice_version_past_postgres_integer_is_refused(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    too_big = {**SHEET_OFF, "notice_version": 2**31}
    async with sheet_client(databases.app, FakeSheets()) as client:
        await client.post(f"/v1/people/{user_id}/assets", json=SWITCH_ON, headers=CALLER)
        answer = await client.post(_path(user_id, "/choice"), json=too_big, headers=CALLER)
    assert answer.status_code == 422


async def test_a_code_is_refused_until_the_sheet_is_switched_on(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with sheet_client(databases.app, FakeSheets()) as client:
        await client.post(f"/v1/people/{user_id}/assets", json=SWITCH_ON, headers=CALLER)
        answer = await client.post(_path(user_id, "/code"), headers=CALLER)
    assert (answer.status_code, await _count(databases, sheet_link_codes)) == (403, 0)


async def test_a_connected_sheet_reads_back_with_its_link(databases: Databases) -> None:
    sheets = FakeSheets()
    async with sheet_client(databases.app, sheets) as client:
        user_id = await _agreed_person(databases, client)
        status = await _connect(client, sheets, user_id)
        read = (await client.get(_path(user_id), headers=CALLER)).json()
    assert (status, read["assets_on"], read["is_on"]) == ("connected", True, True)
    assert read["address"] == SERVICE_ACCOUNT
    assert read["connection"]["status"] == "connected"
    assert read["connection"]["link"] == f"https://docs.google.com/spreadsheets/d/{SHEET_ID}/edit"


async def test_a_check_before_any_code_answers_with_a_new_code(databases: Databases) -> None:
    link = f"https://docs.google.com/spreadsheets/d/{SHEET_ID}/edit"
    async with sheet_client(databases.app, FakeSheets()) as client:
        user_id = await _agreed_person(databases, client)
        answer = await client.post(_path(user_id, "/check"), json={"link": link}, headers=CALLER)
    body = answer.json()
    assert (body["status"], body["problem"], len(body["code"])) == ("problem", "code_expired", 6)


async def test_someone_else_reads_none_of_my_sheet(databases: Databases) -> None:
    sheets = FakeSheets()
    async with sheet_client(databases.app, sheets) as client:
        me = await _agreed_person(databases, client)
        await _connect(client, sheets, me)
        someone_else = await _agreed_person(databases, client)
        theirs = (await client.get(_path(someone_else), headers=CALLER)).json()
    assert theirs["connection"] is None


async def test_someone_else_cant_connect_my_sheet(databases: Databases) -> None:
    sheets = FakeSheets()
    link = f"https://docs.google.com/spreadsheets/d/{SHEET_ID}/edit"
    async with sheet_client(databases.app, sheets) as client:
        me = await _agreed_person(databases, client)
        my_code = (await client.post(_path(me, "/code"), headers=CALLER)).json()["code"]
        sheets.add_sheet(SHEET_ID, a1=my_code)
        someone_else = await _agreed_person(databases, client)
        await client.post(_path(someone_else, "/code"), headers=CALLER)
        answer = await client.post(
            _path(someone_else, "/check"), json={"link": link}, headers=CALLER
        )
    assert answer.json()["problem"] == "wrong_code"
    assert await _count(databases, sheet_connections) == 0


async def test_switching_off_deletes_the_connection_its_queue_row_and_code(
    databases: Databases,
) -> None:
    sheets = FakeSheets()
    async with sheet_client(databases.app, sheets) as client:
        user_id = await _agreed_person(databases, client)
        await _connect(client, sheets, user_id)
        await client.post(_path(user_id, "/code"), headers=CALLER)
        answer = await client.post(_path(user_id, "/choice"), json=SHEET_OFF, headers=CALLER)
        read = (await client.get(_path(user_id), headers=CALLER)).json()
    left = [
        await _count(databases, table)
        for table in (sheet_connections, sheet_updates, sheet_link_codes)
    ]
    assert (answer.status_code, left, read["is_on"]) == (200, [0, 0, 0], False)


async def test_without_a_google_key_the_sheet_routes_answer_503(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with sheet_client(databases.app, None) as client:
        read = await client.get(_path(user_id), headers=CALLER)
        code = await client.post(_path(user_id, "/code"), headers=CALLER)
    assert (read.status_code, code.status_code) == (503, 503)
    assert "GOOGLE_SHEETS_KEY_FILE is not set" in read.json()["detail"]


async def test_switching_off_works_without_a_google_key(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with sheet_client(databases.app, None) as client:
        answer = await client.post(_path(user_id, "/choice"), json=SHEET_OFF, headers=CALLER)
    assert answer.json()["is_on"] is False
