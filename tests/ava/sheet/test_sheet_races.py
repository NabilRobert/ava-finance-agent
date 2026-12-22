"""The Google Sheet when two things happen at once (A6a): a queue write still on its way to
Google when the person disconnects or switches the Catatan tabs off, and the bot's
lost-sheet loop ticking in the middle of a 🔁 Coba lagi. Each holds one step at a gate so
the other lands in between."""

import asyncio
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime

import pytest
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncEngine

import ava.sheet.retry as retry_module
from ava.agreement import CURRENT_VERSION
from ava.agreement.acceptance import record_acceptance
from ava.content.sheet_tables import SheetLanguage, sheet_connections
from ava.content.tables import users
from ava.metadata.vocabulary import AgreementChannel
from ava.sheet.changed_tabs import Render
from ava.sheet.google_json import Request
from ava.sheet.render import render_parts
from ava.sheet.render.entry_words import ENTRY_WORDS
from ava.sheet.render.words import WORDS
from ava.sheet.services import SheetServices
from ava.sheet.update import Outcome, update_sheet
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

TELEGRAM_ID = 424242
ENTRIES_ON = {"is_on": True, "notice_version": 1, "channel": "web"}
ENTRIES_OFF = {**ENTRIES_ON, "is_on": False}


class GatedSheets(FakeSheets):
    """The next write waits at a gate: a queue write on its way to Google."""

    def __init__(self) -> None:
        super().__init__()
        self.gate: asyncio.Event | None = None
        self.entered = asyncio.Event()

    async def batch_update(self, sheet_id: str, requests: Sequence[Request]) -> None:
        if self.gate is not None:
            gate, self.gate = self.gate, None
            self.entered.set()
            await gate.wait()
        await super().batch_update(sheet_id, requests)


async def _something_new_to_write(
    databases: Databases, user_id: uuid.UUID, *, entries_too: bool = False
) -> None:
    forgotten = {"written_hash": None} | ({"entries_written_hash": None} if entries_too else {})
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(sheet_connections)
            .where(sheet_connections.c.user_id == user_id)
            .values(**forgotten)
        )


async def test_a_write_landing_after_putuskan_leaves_the_stopped_line_last(
    databases: Databases,
) -> None:
    sheets = GatedSheets()
    async with sheet_client(databases.app, sheets) as client:
        user_id = await agreed_person(databases, client)
        assert await connect(client, sheets, user_id) == "connected"
        found = (await client.get(sheet_path(user_id), headers=CALLER)).json()
        language = SheetLanguage(found["connection"]["language"])
        await _something_new_to_write(databases, user_id)
        gate = asyncio.Event()
        sheets.gate = gate
        services = services_like(sheets)
        now = datetime.now(UTC)
        writing = asyncio.create_task(
            update_sheet(databases.app, services, user_id, now, render_parts)
        )
        await sheets.entered.wait()
        off = await client.post(sheet_path(user_id, "/choice"), json=SHEET_OFF, headers=CALLER)
        gate.set()
        outcome = await writing
    assert off.status_code == 200
    assert outcome == Outcome.GONE
    stopped = WORDS[language].stopped.split("{")[0]  # "Yosan berhenti … pada "
    assert stopped in str(sheets.sheets[SHEET_ID].batches[-1])


async def test_a_write_landing_after_catatan_off_leaves_its_stopped_line_last(
    databases: Databases,
) -> None:
    sheets = GatedSheets()
    async with sheet_client(databases.app, sheets) as client:
        user_id = await agreed_person(databases, client)
        assert await connect(client, sheets, user_id) == "connected"
        await client.post(sheet_path(user_id, "/entries"), json=ENTRIES_ON, headers=CALLER)
        services = services_like(sheets)
        await update_sheet(databases.app, services, user_id, datetime.now(UTC), render_parts)
        await _something_new_to_write(databases, user_id, entries_too=True)
        gate = asyncio.Event()
        sheets.gate = gate
        writing = asyncio.create_task(
            update_sheet(databases.app, services, user_id, datetime.now(UTC), render_parts)
        )
        await sheets.entered.wait()
        off = await client.post(sheet_path(user_id, "/entries"), json=ENTRIES_OFF, headers=CALLER)
        gate.set()
        outcome = await writing
        language = (await client.get(sheet_path(user_id), headers=CALLER)).json()
    assert off.status_code == 200
    assert outcome == Outcome.WRITTEN  # the sheet itself stays connected
    stopped = ENTRY_WORDS[language["connection"]["language"]].stopped.split("{")[0]
    last = sheets.sheets[SHEET_ID].batches[-1]
    catatan = {tab.tab_id for tab in sheets.sheets[SHEET_ID].tabs[2:]}
    assert stopped in str(last)
    assert {int_at(request, "updateCells", "start", "sheetId") for request in last} == catatan


async def _reachable_on_telegram(databases: Databases, user_id: uuid.UUID) -> None:
    async with databases.app.begin() as connection:
        await connection.execute(
            update(users).where(users.c.user_id == user_id).values(telegram_user_id=TELEGRAM_ID)
        )
    async with databases.owner.begin() as connection:
        await record_acceptance(
            connection, user_id, CURRENT_VERSION, AgreementChannel.BOT, datetime.now(UTC)
        )


async def test_a_retry_that_fails_again_is_never_listed_for_a_telegram_message(
    databases: Databases, monkeypatch: pytest.MonkeyPatch
) -> None:
    sheets = FakeSheets()
    listed_meanwhile: list[object] = []
    async with sheet_client(databases.app, sheets) as client:
        user_id = await agreed_person(databases, client)
        assert await connect(client, sheets, user_id) == "connected"
        await _something_new_to_write(databases, user_id)
        await _reachable_on_telegram(databases, user_id)
        sheets.sheets[SHEET_ID].shared_as = None  # unshared
        services = services_like(sheets)
        await update_sheet(databases.app, services, user_id, datetime.now(UTC), render_parts)
        async with databases.owner.begin() as connection:  # the loss was told on Telegram
            await connection.execute(
                update(sheet_connections)
                .where(sheet_connections.c.user_id == user_id)
                .values(lost_told_at=sheet_connections.c.lost_at)
            )
        real_update = retry_module.update_sheet

        async def update_then_the_bots_minute(
            engine: AsyncEngine,
            services: SheetServices,
            user_id: uuid.UUID,
            now: datetime,
            render: Render,
        ) -> Outcome:
            outcome = await real_update(engine, services, user_id, now, render)
            listed = (await client.get("/v1/sheet/lost", headers=CALLER)).json()["sheets"]
            listed_meanwhile.extend(loss for loss in listed if loss["user_id"] == str(user_id))
            return outcome

        monkeypatch.setattr(retry_module, "update_sheet", update_then_the_bots_minute)
        answer = await client.post(sheet_path(user_id, "/retry"), headers=CALLER)
    assert answer.json()["status"] == "problem"
    assert listed_meanwhile == []
