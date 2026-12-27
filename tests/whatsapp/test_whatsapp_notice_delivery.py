"""A notice Ava kept for a WhatsApp-only person is marked told only once the reply carrying
it was sent (bug 139): a failed send leaves it for the next reply, a lost mark tells it
twice, and two messages at once still tell it once."""

import asyncio
import uuid
from datetime import UTC, datetime

import httpx
import pytest
from sqlalchemy import select, update

from ava.content.tables import users
from bot.lines_id import ID as BOT_ID
from whatsapp.lines import LINES

from ..conftest import Databases
from ..support.whatsapp_people import connected_person
from ..support.whatsapp_talk import talk

ID = LINES["id"]
OWED_AT = datetime(2026, 12, 26, 7, 2, tzinfo=UTC)  # 14:02 in Jakarta
SIGNED_IN = ID.new_sign_in.format(time="26/12 14:02", not_me="bukan saya")
PASSWORD_CHANGED = ID.sign_in_changed.format(not_me="bukan saya")
# Each notice kept on the person's row, and the line that tells it.
OWED: dict[str, tuple[dict[str, object], str]] = {
    "sign_in": ({"signin_notice_due_at": OWED_AT}, SIGNED_IN),
    "password": ({"password_notice_due_at": OWED_AT}, PASSWORD_CHANGED),
    "pause": ({"freeze_notice_due_at": OWED_AT, "frozen_at": OWED_AT}, BOT_ID.frozen),
}


async def _owed(databases: Databases, values: dict[str, object]) -> tuple[uuid.UUID, str]:
    user_id, lid = await connected_person(databases.app, telegram_user_id=None)
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users)
            .where(users.c.user_id == user_id)
            .values(time_zone="Asia/Jakarta", **values)
        )
    return user_id, lid


async def _sessions_ended(databases: Databases, user_id: uuid.UUID) -> bool:
    query = select(users.c.sessions_valid_after).where(users.c.user_id == user_id)
    async with databases.owner.connect() as connection:
        return await connection.scalar(query) is not None


@pytest.mark.parametrize("kind", OWED)
async def test_a_notice_whose_reply_could_not_be_sent_comes_with_the_next_one(
    databases: Databases, kind: str
) -> None:
    values, told = OWED[kind]
    _, lid = await _owed(databases, values)
    async with talk(databases.app) as chat:
        chat.waha.is_down = True
        await chat.say(lid, "bantuan")
        chat.waha.is_down = False
        next_reply = await chat.say(lid, "bantuan")
        after = await chat.say(lid, "bantuan")
    assert told in next_reply
    assert told not in after  # and then it is told


async def test_a_reply_cut_off_after_its_notice_tells_the_notice_again(
    databases: Databases, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Only a reply that went whole marks its notices: telling twice beats losing one."""
    _, lid = await _owed(databases, OWED["sign_in"][0])
    async with talk(databases.app) as chat:
        real_send = chat.waha.handle

        def cut_after_the_notice(request: httpx.Request) -> httpx.Response:
            is_help = request.url.path.endswith("/sendText") and SIGNED_IN not in str(
                request.content.decode()
            )
            return httpx.Response(500) if is_help else real_send(request)

        with monkeypatch.context() as patch:
            patch.setattr(chat.waha, "handle", cut_after_the_notice)
            await chat.say(lid, "bantuan")
        again = await chat.say(lid, "bantuan")
    assert SIGNED_IN in again


async def test_when_ava_cannot_mark_them_the_notices_come_again(
    databases: Databases, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The reply went, so the person isn't answered again; the notice repeats once."""
    _, lid = await _owed(databases, OWED["password"][0])

    async def ava_is_down(*_: object) -> None:
        raise httpx.ConnectError("Ava is down")

    async with talk(databases.app) as chat:
        with monkeypatch.context() as patch:
            patch.setattr("ava_client.whatsapp.WhatsApp.notices_told", ava_is_down)
            first = await chat.say(lid, "bantuan")
        second = await chat.say(lid, "bantuan")
        third = await chat.say(lid, "bantuan")
    assert PASSWORD_CHANGED in first
    assert PASSWORD_CHANGED in second
    assert PASSWORD_CHANGED not in third


async def test_two_messages_at_once_tell_a_notice_once(databases: Databases) -> None:
    _, lid = await _owed(databases, OWED["sign_in"][0])
    async with talk(databases.app) as chat:
        await asyncio.gather(chat.say(lid, "bantuan"), chat.say(lid, "kopi 35rb"))
    assert chat.waha.texts.count(SIGNED_IN) == 1  # all that was sent: each say's share overlaps


async def test_bukan_saya_answers_nothing_the_person_never_received(databases: Databases) -> None:
    user_id, lid = await _owed(databases, OWED["sign_in"][0])
    async with talk(databases.app) as chat:
        chat.waha.is_down = True
        await chat.say(lid, "bantuan")
        chat.waha.is_down = False
        brought = await chat.say(lid, "bukan saya")
        assert not await _sessions_ended(databases, user_id)
        answered = await chat.say(lid, "bukan saya")
    assert brought[-1] == SIGNED_IN
    assert answered == [ID.signed_out_everywhere.format(web="web")]
    assert await _sessions_ended(databases, user_id)
