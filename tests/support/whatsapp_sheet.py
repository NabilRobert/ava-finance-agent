"""People with a Google Sheet talking to Yosan on WhatsApp (D120), Google faked."""

import uuid
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import dataclass, replace
from datetime import UTC, datetime

from pydantic_ai.models.function import FunctionModel
from sqlalchemy import func, select, update

from ava.content.sheet_tables import SheetStatus, sheet_connections
from ava.sheet.render import render_parts
from ava.sheet.update import Outcome, update_sheet

from ..conftest import Databases
from .ava_client import admin_headers, headers
from .sheet_api_client import SHEET_ID, SHEET_ON, connect, services_like, sheet_path
from .sheet_fakes import FakeSheets
from .whatsapp_assets import switch_assets_on
from .whatsapp_people import connected_person
from .whatsapp_talk import Talk, talk


@dataclass(frozen=True)
class SheetChat:
    """Someone let in, their chat, and the fake Google behind Yosan."""

    databases: Databases
    chat: Talk
    sheets: FakeSheets
    user_id: uuid.UUID
    lid: str

    async def say(self, text: str) -> list[str]:
        return await self.chat.say(self.lid, text)

    async def connect_sheet(self) -> None:
        """The sheet's notice agreed and an empty sheet connected, as the web does it."""
        path = sheet_path(self.user_id, "/choice")
        agreed = await self.chat.ava.post(path, json=SHEET_ON, headers=headers())
        assert agreed.is_success, agreed.text
        assert await connect(self.chat.ava, self.sheets, self.user_id) == "connected"

    async def is_connected(self) -> bool:
        query = select(func.count()).where(sheet_connections.c.user_id == self.user_id)
        async with self.databases.owner.connect() as connection:
            return await connection.scalar(query) == 1

    async def pause_sheet(self) -> None:
        async with self.databases.owner.begin() as connection:
            await connection.execute(update(sheet_connections).values(status=SheetStatus.PAUSED))

    async def lose_sheet(self) -> None:
        """The person stops sharing it (or deletes it: Google says the same), and Yosan's
        next write finds out."""
        self.sheets.sheets[SHEET_ID].shared_as = None
        assert await self.write_sheet() == Outcome.LOST

    async def write_sheet(self) -> Outcome:
        """One update, as the queue does it."""
        services = services_like(self.sheets)
        now = datetime.now(UTC)
        return await update_sheet(self.databases.app, services, self.user_id, now, render_parts)

    async def set_frozen(self, is_frozen: bool) -> None:
        """Paused or unpaused by the admin, as the admin page does it (D102)."""
        path = f"/v1/admin/people/{self.user_id}/{'freeze' if is_frozen else 'unfreeze'}"
        body = {"reason": "asked"} if is_frozen else None
        changed = await self.chat.ava.post(path, json=body, headers=admin_headers())
        assert changed.is_success, changed.text


def give_google(chat: Talk, sheets: FakeSheets) -> None:
    """Yosan gets a Google key, and `sheets` is its Google."""
    assert chat.ava_app is not None
    sheets.add_template()
    chat.ava_app.state.ava = replace(chat.ava_app.state.ava, sheet=services_like(sheets))


@asynccontextmanager
async def sheet_chat(
    databases: Databases, telegram_user_id: int | None = None, model: FunctionModel | None = None
) -> AsyncGenerator[SheetChat]:
    """An Indonesian speaker on WhatsApp with assets on and no sheet connected yet. `model`
    answers their questions, as in `talk`."""
    async with talk(databases.app, model, is_assets_open=True) as chat:
        sheets = FakeSheets()
        give_google(chat, sheets)
        user_id, lid = await connected_person(databases.app, telegram_user_id=telegram_user_id)
        await switch_assets_on(chat, user_id)
        await chat.say(lid, "bantuan")  # the day's first message may bring a summary
        yield SheetChat(databases, chat, sheets, user_id, lid)
