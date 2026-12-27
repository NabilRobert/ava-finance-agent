"""A WhatsApp connected to an account with Telegram is told there at once, with a "Not me"
that disconnects that WhatsApp and signs out every browser (bug 138d). A web session alone,
perhaps an intruder's, could connect one without the owner ever hearing of it."""

import logging
import uuid

import httpx
import pytest
from aiogram.methods import SendMessage
from sqlalchemy import select

from ava.content.tables import users
from ava.content.whatsapp_tables import whatsapp_connect_codes
from ava_client.whatsapp import OwnerTelegramJson
from bot.signin import not_me_whatsapp_button
from bot.signin_lines import signin_lines_in
from whatsapp.owner_notice import TelegramOwnerNotice

from ..conftest import Databases
from ..support.ava_client import headers
from ..support.fake_telegram import FAKE_TOKEN, FakeSession
from ..support.whatsapp_fixtures import new_lid
from ..support.whatsapp_people import TELEGRAM_ID, ready_person, whatsapp_id_of
from ..support.whatsapp_talk import Talk, talk
from .test_whatsapp_admin_notice import DownSession

OWNER: OwnerTelegramJson = {"telegram_user_id": 5151, "language": "id", "connection_mark": 42}


async def _connect(chat: Talk, user_id: uuid.UUID, lid: str) -> None:
    await chat.say(lid, f"HUBUNGKAN {await chat.new_code(user_id)}")
    await chat.say(lid, "ya")


async def _not_me(chat: Talk, user_id: uuid.UUID, mark: int) -> httpx.Response:
    body = {"connection_mark": mark}
    return await chat.ava.post(
        f"/v1/people/{user_id}/whatsapp/not-me", json=body, headers=headers()
    )


async def _sessions_ended(databases: Databases, user_id: uuid.UUID) -> bool:
    query = select(users.c.sessions_valid_after).where(users.c.user_id == user_id)
    async with databases.owner.connect() as connection:
        return await connection.scalar(query) is not None


async def test_every_whatsapp_connected_or_replaced_is_told_on_telegram(
    databases: Databases,
) -> None:
    user_id = await ready_person(databases.app)
    first, second = new_lid(), new_lid()
    async with talk(databases.app) as chat:
        await _connect(chat, user_id, first)  # perhaps the owner, from their own phone
        await _connect(chat, user_id, second)  # a replacement, perhaps an intruder's
    assert [told["telegram_user_id"] for told in chat.owners.told] == [TELEGRAM_ID, TELEGRAM_ID]
    assert chat.owners.told[0]["language"] == "id"
    assert chat.owners.told[0]["connection_mark"] < chat.owners.told[1]["connection_mark"]


async def test_not_me_disconnects_that_whatsapp_drops_codes_and_ends_sessions(
    databases: Databases,
) -> None:
    user_id, intruder = await ready_person(databases.app), new_lid()
    async with talk(databases.app) as chat:
        await _connect(chat, user_id, intruder)
        await chat.new_code(user_id)  # a code the intruder made for another phone
        answered = await _not_me(chat, user_id, chat.owners.told[-1]["connection_mark"])
    assert answered.json() == {"outcome": "disconnected"}
    assert await whatsapp_id_of(databases.app, user_id) is None
    codes = select(whatsapp_connect_codes.c.user_id).where(
        whatsapp_connect_codes.c.user_id == user_id
    )
    async with databases.owner.connect() as connection:
        assert (await connection.execute(codes)).first() is None
    assert await _sessions_ended(databases, user_id)


async def test_an_old_not_me_never_cuts_off_a_newer_whatsapp(databases: Databases) -> None:
    user_id, old, rightful = await ready_person(databases.app), new_lid(), new_lid()
    async with talk(databases.app) as chat:
        await _connect(chat, user_id, old)
        old_mark = chat.owners.told[-1]["connection_mark"]
        await _connect(chat, user_id, rightful)
        answered = await _not_me(chat, user_id, old_mark)
    assert answered.json() == {"outcome": "already_gone"}
    assert await whatsapp_id_of(databases.app, user_id) == rightful
    assert await _sessions_ended(databases, user_id)


async def test_not_me_for_nobody_is_not_found(databases: Databases) -> None:
    async with talk(databases.app) as chat:
        assert (await _not_me(chat, uuid.uuid4(), 1)).status_code == 404


async def test_the_notice_goes_to_the_owner_with_the_connection_s_not_me() -> None:
    session = FakeSession()
    await TelegramOwnerNotice(FAKE_TOKEN, session).tell_whatsapp_connected(OWNER)
    [sent] = session.sent
    assert isinstance(sent, SendMessage)
    lines = signin_lines_in("id")
    assert (sent.chat_id, sent.text) == (5151, lines.whatsapp_notice)
    assert sent.reply_markup == not_me_whatsapp_button(lines, 42)


async def test_a_failed_send_is_logged_not_raised(caplog: pytest.LogCaptureFixture) -> None:
    """Ava has already connected the chat: the person's "Terhubung" never waits on Telegram."""
    with caplog.at_level(logging.WARNING):
        await TelegramOwnerNotice(FAKE_TOKEN, DownSession()).tell_whatsapp_connected(OWNER)
    assert "whatsapp_owner_notice_failed" in caplog.text
