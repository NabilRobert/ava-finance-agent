"""The Catatan tabs' routes (src/ava/api/sheet_entries.py; sheet 2.1, D49): on only for a
connected sheet under the current notice, off with a stopped line on those two tabs only,
read back on the sheet's own GET, and ended with the sheet itself."""

from datetime import UTC, datetime

import pytest
from sqlalchemy import select

from ava.api.sheet_entries import SWITCHES_PER_HOUR
from ava.content.asset_tables import feature_choices
from ava.content.sheet_tables import sheet_connections, sheet_updates
from ava.metadata.vocabulary import Feature
from ava.notices.sheet_entries import NOTICE_VERSION, notice_text
from ava.sheet.render import render_parts
from ava.sheet.update import update_sheet
from tests.conftest import Databases
from tests.support.sheet_api_client import (
    CALLER,
    SHEET_ID,
    SHEET_OFF,
    agreed_person,
    connect,
    count_rows,
    services_like,
    sheet_client,
    sheet_path,
)
from tests.support.sheet_fakes import FakeSheets
from tests.support.sheet_json import int_at

ENTRIES_ON = {"is_on": True, "notice_version": NOTICE_VERSION, "channel": "web"}
ENTRIES_OFF = {**ENTRIES_ON, "is_on": False}
STOPPED_ENTRIES = "berhenti memperbarui catatan ini"


@pytest.mark.parametrize("language", ["id", "en", "ja"])
def test_the_notice_says_business_entries_are_never_written(language: str) -> None:
    text = notice_text(language)  # pyright: ignore[reportArgumentType]
    assert {"id": "bisnis", "en": "Business", "ja": "ビジネス"}[language] in text


async def _entries_choices(databases: Databases) -> list[bool]:
    async with databases.owner.connect() as connection:
        found = await connection.execute(
            select(feature_choices.c.is_on)
            .where(feature_choices.c.feature == Feature.GOOGLE_SHEET_ENTRIES)
            .order_by(feature_choices.c.chosen_at)
        )
        return list(found.scalars())


async def test_switching_on_before_a_sheet_is_connected_is_refused(databases: Databases) -> None:
    async with sheet_client(databases.app, FakeSheets()) as client:
        user_id = await agreed_person(databases, client)
        answer = await client.post(sheet_path(user_id, "/entries"), json=ENTRIES_ON, headers=CALLER)
    assert answer.status_code == 409
    assert await _entries_choices(databases) == []


async def test_switching_on_under_an_older_notice_is_refused(databases: Databases) -> None:
    sheets = FakeSheets()
    stale = {**ENTRIES_ON, "notice_version": NOTICE_VERSION + 1}
    async with sheet_client(databases.app, sheets) as client:
        user_id = await agreed_person(databases, client)
        await connect(client, sheets, user_id)
        answer = await client.post(sheet_path(user_id, "/entries"), json=stale, headers=CALLER)
    assert answer.status_code == 409
    assert await _entries_choices(databases) == []


async def test_switching_on_records_the_choice_and_makes_the_sheet_due(
    databases: Databases,
) -> None:
    sheets = FakeSheets()
    async with sheet_client(databases.app, sheets) as client:
        user_id = await agreed_person(databases, client)
        await connect(client, sheets, user_id)
        await update_sheet(
            databases.app, services_like(sheets), user_id, datetime.now(UTC), render_parts
        )
        answer = await client.post(sheet_path(user_id, "/entries"), json=ENTRIES_ON, headers=CALLER)
        read = (await client.get(sheet_path(user_id), headers=CALLER)).json()
    assert answer.status_code == 200
    assert (read["entries_on"], read["entries_notice_version"]) == (True, NOTICE_VERSION)
    assert await count_rows(databases, sheet_updates) == 1


async def test_switching_off_stops_only_the_catatan_tabs(databases: Databases) -> None:
    sheets = FakeSheets()
    async with sheet_client(databases.app, sheets) as client:
        user_id = await agreed_person(databases, client)
        await connect(client, sheets, user_id)
        await client.post(sheet_path(user_id, "/entries"), json=ENTRIES_ON, headers=CALLER)
        await update_sheet(
            databases.app, services_like(sheets), user_id, datetime.now(UTC), render_parts
        )
        entries_tabs = {tab.tab_id for tab in sheets.sheets[SHEET_ID].tabs[2:]}
        await client.post(sheet_path(user_id, "/entries"), json=ENTRIES_OFF, headers=CALLER)
    last = sheets.sheets[SHEET_ID].batches[-1]
    written_tabs = {int_at(request, "updateCells", "start", "sheetId") for request in last}
    async with databases.owner.connect() as connection:
        row = (await connection.execute(select(sheet_connections))).mappings().one()
    assert STOPPED_ENTRIES in str(last)
    assert written_tabs == entries_tabs
    assert {row["entries_tab_id"], row["monthly_tab_id"]} == entries_tabs  # kept for switching on
    assert row["entries_written_hash"] is None
    assert await _entries_choices(databases) == [True, False]


async def test_switching_off_again_writes_nothing_more_to_google(databases: Databases) -> None:
    sheets = FakeSheets()
    async with sheet_client(databases.app, sheets) as client:
        user_id = await agreed_person(databases, client)
        await connect(client, sheets, user_id)
        await client.post(sheet_path(user_id, "/entries"), json=ENTRIES_ON, headers=CALLER)
        await update_sheet(
            databases.app, services_like(sheets), user_id, datetime.now(UTC), render_parts
        )
        await client.post(sheet_path(user_id, "/entries"), json=ENTRIES_OFF, headers=CALLER)
        writes_after_off = len(sheets.writes())
        again = [
            await client.post(sheet_path(user_id, "/entries"), json=ENTRIES_OFF, headers=CALLER)
            for _ in range(3)
        ]
    assert [answer.status_code for answer in again] == [200, 200, 200]
    assert len(sheets.writes()) == writes_after_off
    assert await _entries_choices(databases) == [True, False]


async def test_switching_on_and_off_over_and_over_stops_at_the_hourly_limit(
    databases: Databases,
) -> None:
    sheets = FakeSheets()
    async with sheet_client(databases.app, sheets) as client:
        user_id = await agreed_person(databases, client)
        await connect(client, sheets, user_id)
        await update_sheet(
            databases.app, services_like(sheets), user_id, datetime.now(UTC), render_parts
        )
        path = sheet_path(user_id, "/entries")
        for _ in range(SWITCHES_PER_HOUR // 2):
            await client.post(path, json=ENTRIES_ON, headers=CALLER)
            await client.post(path, json=ENTRIES_OFF, headers=CALLER)
        writes_at_the_limit = len(sheets.writes())
        over = await client.post(path, json=ENTRIES_ON, headers=CALLER)
    assert (over.status_code, over.json()["reason"]) == (429, "rate_limited")
    assert len(sheets.writes()) == writes_at_the_limit
    assert len(await _entries_choices(databases)) == SWITCHES_PER_HOUR


async def test_disconnecting_the_sheet_switches_catatan_off_too(databases: Databases) -> None:
    sheets = FakeSheets()
    async with sheet_client(databases.app, sheets) as client:
        user_id = await agreed_person(databases, client)
        await connect(client, sheets, user_id)
        await client.post(sheet_path(user_id, "/entries"), json=ENTRIES_ON, headers=CALLER)
        await client.post(sheet_path(user_id, "/choice"), json=SHEET_OFF, headers=CALLER)
    assert await _entries_choices(databases) == [True, False]


async def test_switching_on_again_rewrites_the_same_two_tabs(databases: Databases) -> None:
    sheets = FakeSheets()
    async with sheet_client(databases.app, sheets) as client:
        user_id = await agreed_person(databases, client)
        await connect(client, sheets, user_id)
        services = services_like(sheets)
        for body in (ENTRIES_ON, ENTRIES_OFF, ENTRIES_ON):
            await client.post(sheet_path(user_id, "/entries"), json=body, headers=CALLER)
            await update_sheet(databases.app, services, user_id, datetime.now(UTC), render_parts)
    sheet = sheets.sheets[SHEET_ID]
    assert len(sheet.tabs) == 4
    assert STOPPED_ENTRIES not in str(sheet.batches[-1])
