"""A conversation with the bot for tests: a fake Telegram on one side, Ava on a test database
on the other. test_bot.py and the other test_bot_*.py files talk to the bot through it."""

import re
import uuid
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path

import httpx
from aiogram import Bot
from pydantic_ai.messages import ToolReturnPart
from sqlalchemy import Table, func, select

from ava.api.app import create_app
from ava.content.tables import users
from ava.people.setup import SetupChoices, finish_setup
from ava.settings import AvaSettings
from ava_client import AvaClient
from bot import replies
from bot.app import build_dispatcher
from bot.people import BotContext
from bot.told_days import TellSentDays

from ..conftest import Databases
from .ava_client import (
    ADMIN_KEY,
    CALLER_KEY,
    MASTER_KEY,
    OPERATOR_CONTACT,
    OPERATOR_NAME,
)
from .fake_telegram import FAKE_TOKEN, FakeSession, Person, last_buttons, texts_to
from .payments import switch_plans
from .report_fakes import reports_on
from .scripted_model import found_entries, scripted_model, services_with
from .sheet_api_client import services_like
from .sheet_fakes import FakeSheets

ADMIN_ID = 9000
PERSON_ID = 4242


def _answer_from_entries(results: list[ToolReturnPart]) -> str:
    entries = found_entries(results)
    cited = " ".join(f"[entry:{entry['entry_id']}]" for entry in entries)
    return f"You have {len(entries)} entries. {cited}"


def is_saved_card(text: str, heading: str, *entry: str) -> bool:
    """A saved card: "✅ <heading> · HH:MM" (the time Yosan saved it), then the entry's
    pieces in order in the box, whatever stands between them (the day, the padding)."""
    heading_line, _, box = text.partition("\n")
    if re.fullmatch(rf"✅ {re.escape(heading)} · \d\d:\d\d", heading_line) is None:
        return False
    return has_in_order(box, *entry)


def has_in_order(text: str, *pieces: str) -> bool:
    return re.search(".*".join(map(re.escape, pieces)), text, re.DOTALL) is not None


@dataclass
class Conversation:
    person: Person
    session: FakeSession
    databases: Databases
    client: AvaClient  # the bot's own client, for loops that run beside polling
    admin: Person  # the admin's own chat with the same bot, for Block and new businesses

    def seen(self) -> list[str]:
        return texts_to(self.session, PERSON_ID)

    def admin_saw(self) -> list[str]:
        return texts_to(self.session, ADMIN_ID)

    async def user_id(self) -> uuid.UUID:
        async with self.databases.app.connect() as connection:
            user_id = await connection.scalar(
                select(users.c.user_id).where(users.c.telegram_user_id == PERSON_ID)
            )
        assert user_id is not None
        return user_id

    async def newcomer_notice(self) -> str:
        """The notice the admin should get about this conversation's person."""
        return replies.newcomer_notice("Tester", "tester", PERSON_ID, str(await self.user_id()))

    async def set_up(self, is_set_up: bool = True) -> None:
        """The person is let in on accepting (D78); unless `is_set_up` is False, their first
        setup (D43) counts as done too, so tests about other things don't meet its question."""
        if not is_set_up:
            return
        user_id = await self.user_id()
        async with self.databases.app.begin() as connection:
            await finish_setup(connection, user_id, SetupChoices(), datetime.now(UTC))

    async def agree_and_set_up(self) -> None:
        """/start, "I agree", then set up: a person ready to use the bot."""
        await self.person.say("/start")
        await self.person.tap(last_buttons(self.session)[0])
        await self.set_up()

    async def count(self, table: Table) -> int:
        async with self.databases.owner.connect() as connection:
            return await connection.scalar(select(func.count()).select_from(table)) or 0


@asynccontextmanager
async def talk_to_bot(
    databases: Databases,
    files_dir: Path,
    operator: tuple[str | None, str | None] = (OPERATOR_NAME, OPERATOR_CONTACT),
    assets_open: bool = False,
    sheets: FakeSheets | None = None,
    is_reports_on: bool = False,
    is_paying: bool = False,
    support_email: str | None = None,
) -> AsyncGenerator[Conversation]:
    """With `sheets`, Yosan has a Google key and FakeSheets is its Google (A6a). With
    `is_reports_on`, /lapor works and Ava keeps reports (D98). With `is_paying`, plans have
    started and there is a made-up account to pay to (D133)."""
    settings = AvaSettings(
        caller_key=CALLER_KEY,
        admin_key=ADMIN_KEY,
        master_key=MASTER_KEY,
        files_dir=files_dir,
        operator_name=operator[0],
        operator_contact=operator[1],
    )
    services = services_with(scripted_model({}, _answer_from_entries))
    services = replace(services, reports_on=is_reports_on)
    ava = create_app(settings, databases.app, services)
    switch_plans(ava, is_paying)
    if sheets is not None:
        sheets.add_template()
        ava.state.ava = replace(ava.state.ava, sheet=services_like(sheets))
    ava.state.ava = replace(ava.state.ava, reports=reports_on() if is_reports_on else None)
    transport = httpx.ASGITransport(app=ava)
    async with httpx.AsyncClient(transport=transport, base_url="http://ava") as http:
        context = BotContext(
            AvaClient(http, CALLER_KEY, "telegram"),
            admin_telegram_id=ADMIN_ID,
            admin_key=ADMIN_KEY,
            assets_open=assets_open,
            support_email=support_email,
            reports_on=is_reports_on,
            is_offer_told=is_paying,
        )
        session = FakeSession()
        bot = Bot(FAKE_TOKEN, session=session)
        session.middleware(TellSentDays(context.client))  # as bot/app.py does
        dispatcher = build_dispatcher(context, is_reports_on)
        person = Person(dispatcher, bot, PERSON_ID, "Tester")
        admin = Person(dispatcher, bot, ADMIN_ID, "Admin")
        yield Conversation(person, session, databases, context.client, admin)
