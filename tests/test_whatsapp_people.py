"""The person behind a WhatsApp chat (D71): a number-keyed person moves onto their LID, a
recycled number reaches nothing, and the daily summary comes with a WhatsApp-only person's
first message of the day (W6).

The LID tests are copied from the finance tracker (financed-the-tracker,
tests/test_lid_move.py at f9482b5), for Yosan's tables.
"""

import asyncio
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncEngine

from ava.content.tables import users
from ava.entries.daily_summary import DaySummaryJson
from ava.whatsapp.connect import WhatsAppChat, find_chat_owner
from ava.whatsapp.people import first_message_summary
from tests.conftest import Databases
from tests.support.whatsapp_people import connect_directly, ready_person, spent_on, whatsapp_id_of

PHONE = "628990000001"
NUMBER_ID = f"{PHONE}@c.us"
LID = "777888999@lid"
MOVE_LOCK_WAIT_SECONDS = 0.3  # long enough for the second call to reach the locked row


async def _owner(engine: AsyncEngine, chat: WhatsAppChat) -> uuid.UUID | None:
    async with engine.begin() as connection:
        return await find_chat_owner(connection, chat)


async def _connected_by_number(engine: AsyncEngine) -> uuid.UUID:
    """Someone WAHA knew only by number when they connected."""
    user_id = await ready_person(engine)
    await connect_directly(engine, user_id, NUMBER_ID, phone=PHONE)
    return user_id


async def test_a_person_connected_by_number_moves_onto_their_lid(databases: Databases) -> None:
    user_id = await _connected_by_number(databases.app)
    assert await _owner(databases.app, WhatsAppChat(LID, PHONE)) == user_id
    assert await whatsapp_id_of(databases.app, user_id) == LID


async def test_after_the_move_the_lid_alone_still_finds_them(databases: Databases) -> None:
    user_id = await _connected_by_number(databases.app)
    await _owner(databases.app, WhatsAppChat(LID, PHONE))
    assert await _owner(databases.app, WhatsAppChat(LID, None)) == user_id


async def test_a_lid_with_no_number_moves_nobody(databases: Databases) -> None:
    user_id = await _connected_by_number(databases.app)
    assert await _owner(databases.app, WhatsAppChat(LID, None)) is None
    assert await whatsapp_id_of(databases.app, user_id) == NUMBER_ID


async def test_a_recycled_number_with_a_new_lid_reaches_nothing(databases: Databases) -> None:
    user_id = await ready_person(databases.app)
    await connect_directly(databases.app, user_id, LID, phone=PHONE)
    assert await _owner(databases.app, WhatsAppChat("123123123@lid", PHONE)) is None
    assert await whatsapp_id_of(databases.app, user_id) == LID


async def test_a_second_message_during_the_move_still_finds_the_person(
    databases: Databases,
) -> None:
    """Two messages at once as the new LID: the one waiting on the move isn't a stranger."""
    user_id = await _connected_by_number(databases.app)
    chat = WhatsAppChat(LID, PHONE)
    async with databases.app.connect() as first_message:
        transaction = await first_message.begin()
        assert await find_chat_owner(first_message, chat) == user_id
        second_message = asyncio.create_task(_owner(databases.app, chat))
        await asyncio.sleep(MOVE_LOCK_WAIT_SECONDS)  # the second now waits on the row lock
        await transaction.commit()
    assert await second_message == user_id


async def _summary(engine: AsyncEngine, user_id: uuid.UUID, now: datetime) -> DaySummaryJson | None:
    async with engine.begin() as connection:
        found = await first_message_summary(connection, user_id, now)
    return found.as_json() if found else None


async def test_someone_who_joined_today_gets_no_summary_of_yesterday(
    databases: Databases,
) -> None:
    """A stranger who signs up in the chat today has no yesterday at Yosan (D89)."""
    user_id, now = await ready_person(databases.app, telegram_user_id=None), datetime.now(UTC)
    async with databases.owner.begin() as connection:
        await connection.execute(update(users).values(created_at=now))
    assert await _summary(databases.app, user_id, now) is None


async def test_a_whatsapp_only_person_gets_yesterday_once(databases: Databases) -> None:
    user_id, now = await ready_person(databases.app, telegram_user_id=None), datetime.now(UTC)
    yesterday = now.date() - timedelta(days=1)
    await spent_on(databases.owner, user_id, yesterday)
    summary = await _summary(databases.app, user_id, now)
    assert summary is not None
    assert (summary["day"], summary["entry_count"], summary["is_today"]) == (
        yesterday.isoformat(),
        1,
        False,
    )
    async with databases.app.begin() as connection:
        await connection.execute(update(users).values(summary_sent_for=yesterday))
    assert await _summary(databases.app, user_id, now) is None


async def test_someone_with_telegram_gets_no_whatsapp_summary(databases: Databases) -> None:
    user_id = await ready_person(databases.app, telegram_user_id=1)
    assert await _summary(databases.app, user_id, datetime.now(UTC)) is None


async def test_a_summary_switched_off_stays_off_on_whatsapp(databases: Databases) -> None:
    user_id = await ready_person(databases.app, telegram_user_id=None)
    async with databases.app.begin() as connection:
        await connection.execute(update(users).values(summary_enabled=False))
    assert await _summary(databases.app, user_id, datetime.now(UTC)) is None
