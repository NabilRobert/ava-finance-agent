"""No span and no log holds a sheet's id, its A1 code or anything read from a cell (design,
section 4; A6a "done when" 5), across the whole life of a connection: every refusal, the
connect, the buttons on a connected sheet, a loss and its message, Coba lagi, Ganti sheet
and Putuskan."""

import logging
import uuid
from datetime import UTC, datetime

import httpx
import pytest
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from ava.sheet.render import render_parts
from ava.sheet.update import update_sheet
from tests.conftest import Databases
from tests.support.sheet_api_client import (
    CALLER,
    SHEET_ID,
    SHEET_OFF,
    agreed_person,
    connect,
    link_to,
    services_like,
    sheet_client,
    sheet_path,
)
from tests.support.sheet_fakes import EDITOR, FakeSheets

FULL_SHEET_ID = "1SomeoneElsesFullSheet_abcdefghijklmnopqrstu"
NEW_SHEET_ID = "1ANewEmptySheet_abcdefghijklmnopqrstuvwxyz0"
WRONG_A1 = "WRONGA1"
PRIVATE_CELL = "tabungan rahasia 987654"


async def _check(client: httpx.AsyncClient, user_id: uuid.UUID, link: str) -> None:
    await client.post(sheet_path(user_id, "/check"), json={"link": link}, headers=CALLER)


async def _refusals(client: httpx.AsyncClient, sheets: FakeSheets, user_id: uuid.UUID) -> str:
    """Each refusal that reads the sheet once; returns the live code."""
    code = (await client.post(sheet_path(user_id, "/code"), headers=CALLER)).json()["code"]
    await _check(client, user_id, "https://example.com/" + SHEET_ID)  # not a Sheets link
    await _check(client, user_id, link_to(SHEET_ID))  # not shared: nothing there yet
    sheets.add_sheet(SHEET_ID, a1=WRONG_A1)
    await _check(client, user_id, link_to(SHEET_ID))  # wrong code
    full = sheets.add_sheet(FULL_SHEET_ID, a1=code)
    full.values["Sheet1"] = [[code, PRIVATE_CELL]]
    await _check(client, user_id, link_to(FULL_SHEET_ID))  # not empty
    del sheets.sheets[SHEET_ID]
    return code


async def _losing_and_retrying(
    databases: Databases, client: httpx.AsyncClient, sheets: FakeSheets, user_id: uuid.UUID
) -> None:
    services = services_like(sheets)
    await update_sheet(databases.app, services, user_id, datetime.now(UTC), render_parts)
    sheets.sheets[SHEET_ID].shared_as = None
    await update_sheet(databases.app, services, user_id, datetime.now(UTC), render_parts)
    await client.get("/v1/sheet/lost", headers=CALLER)
    await client.post(sheet_path(user_id, "/retry"), headers=CALLER)  # still unshared
    sheets.sheets[SHEET_ID].shared_as = EDITOR
    await client.post(sheet_path(user_id, "/retry"), headers=CALLER)


def _everything_recorded(spans: InMemorySpanExporter, caplog: pytest.LogCaptureFixture) -> str:
    recorded = [caplog.text]
    for span in spans.get_finished_spans():
        recorded.append(span.name)
        recorded.extend(f"{key}={value}" for key, value in (span.attributes or {}).items())
        recorded.append(str(span.status.description))
        for event in span.events:
            recorded.extend(f"{key}={value}" for key, value in (event.attributes or {}).items())
    return "\n".join(recorded)


async def test_no_span_or_log_holds_a_sheet_id_a_code_or_a_cell(
    databases: Databases, spans: InMemorySpanExporter, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    sheets = FakeSheets()
    async with sheet_client(databases.app, sheets) as client:
        user_id = await agreed_person(databases, client)
        code = await _refusals(client, sheets, user_id)
        assert await connect(client, sheets, user_id) == "connected"
        await client.post(sheet_path(user_id, "/refresh"), headers=CALLER)
        await client.patch(sheet_path(user_id), json={"language": "en"}, headers=CALLER)
        await client.get(sheet_path(user_id), headers=CALLER)
        await _losing_and_retrying(databases, client, sheets, user_id)
        await connect(client, sheets, user_id, NEW_SHEET_ID)  # Ganti sheet
        await client.post(sheet_path(user_id, "/choice"), json=SHEET_OFF, headers=CALLER)
    recorded = _everything_recorded(spans, caplog)
    assert spans.get_finished_spans()  # the flow was traced: an empty record proves nothing
    for secret in (SHEET_ID, FULL_SHEET_ID, NEW_SHEET_ID, code, WRONG_A1, PRIVATE_CELL):
        assert secret not in recorded, secret
