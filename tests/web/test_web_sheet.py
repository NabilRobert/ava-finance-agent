"""The web's Google Sheet routes (A6a), end to end through Yosan with a fake Google: a signed-in
person agrees, gets a code, connects with the theme they use, refreshes, sets the sheet's
language, and disconnects; a write needs the change header like any other. What Yosan does
with each call is tested against Yosan itself (tests/ava/sheet/test_sheet_api.py,
tests/ava/sheet/test_sheet_manage.py); here only the pass-through is."""

from collections.abc import AsyncGenerator
from pathlib import Path

import pytest
from sqlalchemy import select

from ava.content.sheet_tables import sheet_connections

from ..conftest import Databases
from ..support.sheet_api_client import SHEET_ID, link_to
from ..support.sheet_fakes import FakeSheets
from ..support.web_harness import ADMIN_TELEGRAM_ID, Web, ava_http, sign_in_approved, web_for

PERSON_ID = 4545


@pytest.fixture
async def sheets() -> FakeSheets:
    return FakeSheets()


@pytest.fixture
async def agreed(databases: Databases, tmp_path: Path, sheets: FakeSheets) -> AsyncGenerator[Web]:
    """Signed in and approved, assets on and the sheet notice agreed from the web."""
    async with ava_http(databases, tmp_path, sheets) as ava, web_for(ava) as web:
        async with web_for(ava) as admin:
            await admin.sign_in(ADMIN_TELEGRAM_ID)
            await sign_in_approved(web, admin, PERSON_ID)
        for notice_path, switch_path in (
            ("/api/assets/notice", "/api/assets"),
            ("/api/sheet/notice", "/api/sheet"),
        ):
            notice = (await web.browser.get(notice_path, params={"language": "en"})).json()
            choice = {"is_on": True, "notice_version": notice["version"]}
            await web.browser.post(switch_path, json=choice, headers=web.change_headers())
        yield web


async def _connect(web: Web, sheets: FakeSheets) -> dict[str, object]:
    code = (await web.browser.post("/api/sheet/code", headers=web.change_headers())).json()
    sheets.add_sheet(SHEET_ID, a1=str(code["code"]))
    body = {"link": link_to(SHEET_ID), "theme": "dun"}
    return (
        await web.browser.post("/api/sheet/check", json=body, headers=web.change_headers())
    ).json()


async def test_connecting_from_the_web_keeps_the_browsers_theme(
    agreed: Web, sheets: FakeSheets, databases: Databases
) -> None:
    checked = await _connect(agreed, sheets)
    found = (await agreed.browser.get("/api/sheet")).json()
    async with databases.owner.connect() as connection:
        theme = await connection.scalar(select(sheet_connections.c.theme))
    assert checked["status"] == "connected"
    assert found["connection"]["link"] == link_to(SHEET_ID)
    assert theme == "dun"


async def test_a_refusal_comes_back_with_its_problem(agreed: Web) -> None:
    await agreed.browser.post("/api/sheet/code", headers=agreed.change_headers())
    body = {"link": "https://example.com/sheet", "theme": "mot"}
    checked = await agreed.browser.post(
        "/api/sheet/check", json=body, headers=agreed.change_headers()
    )
    assert checked.json() == {"status": "problem", "problem": "not_a_sheets_link"}


@pytest.mark.usefixtures("japanese_on")
async def test_refresh_language_and_disconnect_pass_through(
    agreed: Web, sheets: FakeSheets
) -> None:
    await _connect(agreed, sheets)
    headers = agreed.change_headers()
    refreshed = await agreed.browser.post("/api/sheet/refresh", headers=headers)
    again = await agreed.browser.post("/api/sheet/refresh", headers=headers)
    language = await agreed.browser.patch("/api/sheet", json={"language": "ja"}, headers=headers)
    retried = await agreed.browser.post("/api/sheet/retry", headers=headers)  # not lost
    off = {"is_on": False, "notice_version": 1}
    await agreed.browser.post("/api/sheet", json=off, headers=headers)
    after = (await agreed.browser.get("/api/sheet")).json()
    assert (refreshed.status_code, again.status_code) == (200, 429)
    assert language.json()["language"] == "ja"
    assert retried.status_code == 409
    assert (after["is_on"], after["connection"]) == (False, None)


async def test_a_sheet_write_needs_the_change_header(agreed: Web) -> None:
    response = await agreed.browser.post("/api/sheet/code")
    assert response.status_code == 403
