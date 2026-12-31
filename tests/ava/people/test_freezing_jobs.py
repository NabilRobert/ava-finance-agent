"""The daily jobs pass a frozen person by (D102, src/ava/people/freezing.py: not_frozen): no
daily summary on Telegram or WhatsApp, no sheet write and no price refresh, while their
sheet stays due for after Unfreeze."""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncEngine

from ava.agreement import CURRENT_VERSION
from ava.agreement.acceptance import record_acceptance
from ava.content.tables import users
from ava.entries.daily_summary import due_summaries
from ava.metadata.vocabulary import AgreementChannel
from ava.sheet.due import make_due
from ava.sheet.queue import drain_due, queue_refresh
from ava.whatsapp.people import first_message_summary

from ...conftest import Databases
from ...support.ava_client import add_person
from ...support.sheet_fakes import FakeSheets
from ...support.sheet_people import add_savings, connect_person, note_render, services_for
from ...support.whatsapp_people import ready_person, spent_on

NOW = datetime(2026, 12, 15, 3, tzinfo=UTC)
JAKARTA_SECOND_MINUTE = datetime(2026, 12, 7, 17, 2, tzinfo=UTC)  # 00:02 on the 8th in Jakarta


async def _freeze(engine: AsyncEngine, user_id: uuid.UUID) -> None:
    async with engine.begin() as connection:
        await connection.execute(
            update(users).where(users.c.user_id == user_id).values(frozen_at=NOW)
        )


async def _summary_person(databases: Databases) -> uuid.UUID:
    user_id = await add_person(databases.app)
    async with databases.owner.begin() as connection:
        changes = {"telegram_user_id": int(uuid.uuid4().int % 10**9), "time_zone": "Asia/Jakarta"}
        await connection.execute(update(users).where(users.c.user_id == user_id).values(changes))
        await record_acceptance(
            connection, user_id, CURRENT_VERSION, AgreementChannel.BOT, datetime.now(UTC)
        )
    return user_id


async def test_a_frozen_person_gets_no_daily_summary(databases: Databases) -> None:
    frozen = await _summary_person(databases)
    other = await _summary_person(databases)
    await _freeze(databases.owner, frozen)
    async with databases.app.begin() as connection:
        found = await due_summaries(connection, JAKARTA_SECOND_MINUTE, starts_on=None)
    due = {each.user_id for each in found}
    assert other in due
    assert frozen not in due


async def test_a_frozen_persons_sheet_waits_and_the_refresh_skips_them(
    databases: Databases,
) -> None:
    sheets = FakeSheets()
    frozen = await connect_person(databases.owner, sheets)
    other = await connect_person(databases.owner, sheets)
    async with databases.owner.begin() as connection:
        for person in (frozen, other):
            await add_savings(connection, person.user_id, "Tabungan", 5_000_000)
            await make_due(connection, person.user_id, NOW)
    await _freeze(databases.owner, frozen.user_id)
    dealt_with = await drain_due(databases.app, services_for(sheets), note_render, lambda: NOW)
    async with databases.app.begin() as connection:
        queued = await queue_refresh(connection, NOW)
    assert dealt_with == 1  # the other person's write only
    assert sheets.sheets[frozen.sheet_id].batches == []
    assert sheets.sheets[other.sheet_id].batches != []
    assert queued == 1


async def test_a_frozen_whatsapp_person_gets_no_first_message_summary(
    databases: Databases,
) -> None:
    user_id, now = await ready_person(databases.app, telegram_user_id=None), datetime.now(UTC)
    await spent_on(databases.owner, user_id, now.date() - timedelta(days=1))
    await _freeze(databases.owner, user_id)
    async with databases.app.begin() as connection:
        assert await first_message_summary(connection, user_id, now, starts_on=None) is None
