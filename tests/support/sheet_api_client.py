"""Yosan's app with a fake Google, and people who connect a sheet through its routes, for the
tests of the sheet's routes (src/ava/api/sheet.py, api/sheet_manage.py).

`sheet_client` is the app with FakeSheets as Google, or with no Google key when given None.
`services_like` builds the same services the app holds, for running an update the way the
queue does (to lose a sheet, say).
"""

import base64
import tempfile
import uuid
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import replace
from pathlib import Path

import httpx
from sqlalchemy import Table, func, select
from sqlalchemy.ext.asyncio import AsyncEngine

from ava.api.app import create_app
from ava.content.sheet_tables import SheetTheme
from ava.notices.sheet import NOTICE_VERSION
from ava.settings import AvaSettings
from ava.sheet.services import SheetServices
from tests.conftest import Databases
from tests.support.ava_client import CALLER_KEY, MASTER_KEY, add_person
from tests.support.holding_api import SWITCH_ON
from tests.support.scripted_model import failing_model, services_with
from tests.support.sheet_fakes import TEMPLATE_ID, FakeSheets

CALLER = {"X-Caller-Key": CALLER_KEY}
SHEET_ID = "1PersonsOwnSheet_abcdefghijklmnopqrstuvwxyz"
SHEET_ON = {"is_on": True, "notice_version": NOTICE_VERSION, "channel": "web"}
SHEET_OFF = {**SHEET_ON, "is_on": False}


def services_like(sheets: FakeSheets) -> SheetServices:
    """Every theme's template is the one fake template, so a theme passes through as picked."""
    templates = dict.fromkeys(SheetTheme, TEMPLATE_ID)
    return SheetServices(sheets, templates, base64.b64decode(MASTER_KEY))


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
            services = services_like(sheets)
        app.state.ava = replace(app.state.ava, sheet=services)
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://ava") as client:
            yield client


def sheet_path(user_id: uuid.UUID, rest: str = "") -> str:
    return f"/v1/people/{user_id}/sheet{rest}"


def link_to(sheet_id: str) -> str:
    return f"https://docs.google.com/spreadsheets/d/{sheet_id}/edit"


async def agreed_person(databases: Databases, client: httpx.AsyncClient) -> uuid.UUID:
    """A person with assets on and the sheet agreed, nothing connected yet."""
    user_id = await add_person(databases.app)
    await client.post(f"/v1/people/{user_id}/assets", json=SWITCH_ON, headers=CALLER)
    await client.post(sheet_path(user_id, "/choice"), json=SHEET_ON, headers=CALLER)
    return user_id


async def connect(
    client: httpx.AsyncClient, sheets: FakeSheets, user_id: uuid.UUID, sheet_id: str = SHEET_ID
) -> str:
    """A new empty sheet with the person's code in A1, checked: "connected" when it passed."""
    code = (await client.post(sheet_path(user_id, "/code"), headers=CALLER)).json()["code"]
    sheets.add_sheet(sheet_id, a1=code)
    body = {"link": link_to(sheet_id)}
    answer = await client.post(sheet_path(user_id, "/check"), json=body, headers=CALLER)
    return answer.json()["status"]


async def count_rows(databases: Databases, table: Table) -> int:
    async with databases.owner.connect() as connection:
        return await connection.scalar(select(func.count()).select_from(table)) or 0
