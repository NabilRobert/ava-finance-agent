"""WhatsApp can't be disconnected while it is all a person has (D118): with no Telegram and no
email they could reach neither a chat nor the web, nor their own data. They can move to
another number instead."""

import asyncio
import uuid

import httpx
from sqlalchemy import exists, select

from ava.content.account_tables import account_emails
from ava.content.whatsapp_tables import whatsapp_accounts

from ..conftest import Databases
from ..support.ava_client import headers
from ..support.whatsapp_fixtures import new_lid
from ..support.whatsapp_people import add_email, connected_person, ready_person
from ..support.whatsapp_talk import is_agreement, talk

EMAIL = "rina@example.com"
RACES = 5  # each run lets the two removals meet at a slightly different point


async def _disconnect(ava: httpx.AsyncClient, user_id: uuid.UUID) -> httpx.Response:
    return await ava.delete(f"/v1/people/{user_id}/whatsapp", headers=headers())


async def _is_only_way_in(ava: httpx.AsyncClient, user_id: uuid.UUID) -> bool:
    answer = await ava.get(f"/v1/people/{user_id}/whatsapp", headers=headers())
    return bool(answer.json()["is_only_way_in"])


async def _has_a_way_in(databases: Databases, user_id: uuid.UUID) -> bool:
    has_whatsapp = exists().where(whatsapp_accounts.c.user_id == user_id)
    has_email = exists().where(account_emails.c.user_id == user_id)
    async with databases.owner.connect() as connection:
        return bool(await connection.scalar(select(has_whatsapp | has_email)))


async def test_the_only_way_in_is_refused_and_still_answers(databases: Databases) -> None:
    user_id, lid = await connected_person(databases.app, telegram_user_id=None)
    async with talk(databases.app) as chat:
        assert await _is_only_way_in(chat.ava, user_id)
        refused = await _disconnect(chat.ava, user_id)
        after = await chat.say(lid, "kopi 35rb")
    assert refused.status_code == 409
    assert "Rp35.000" in after[-1]


async def test_whatsapp_that_is_not_connected_is_nobodys_only_way_in(databases: Databases) -> None:
    user_id = await ready_person(databases.app, telegram_user_id=None)
    async with talk(databases.app) as chat:
        assert not await _is_only_way_in(chat.ava, user_id)
        assert (await _disconnect(chat.ava, user_id)).status_code == 404


async def test_with_telegram_whatsapp_can_be_disconnected(databases: Databases) -> None:
    user_id, _ = await connected_person(databases.app, telegram_user_id=4242)
    async with talk(databases.app) as chat:
        assert not await _is_only_way_in(chat.ava, user_id)
        assert (await _disconnect(chat.ava, user_id)).status_code == 200


async def test_with_an_email_but_no_telegram_whatsapp_still_stays(databases: Databases) -> None:
    """Their only chat: it can only move, with its own say-so (bug 138)."""
    user_id, _ = await connected_person(databases.app, telegram_user_id=None)
    await add_email(databases.app, user_id, EMAIL)
    async with talk(databases.app) as chat:
        assert not await _is_only_way_in(chat.ava, user_id)
        assert (await _disconnect(chat.ava, user_id)).status_code == 409


async def test_removing_the_email_and_whatsapp_at_once_leaves_one_way_in(
    databases: Databases,
) -> None:
    async with talk(databases.app) as chat:
        for _ in range(RACES):
            user_id, _lid = await connected_person(databases.app, telegram_user_id=None)
            await add_email(databases.app, user_id, f"{user_id.hex}@example.com")
            answers = await asyncio.gather(
                _disconnect(chat.ava, user_id),
                chat.ava.delete(f"/v1/people/{user_id}/email", headers=headers()),
            )
            assert sorted(answer.status_code for answer in answers) == [200, 409]
            assert await _has_a_way_in(databases, user_id)


async def test_refusing_to_remove_the_only_email_keeps_it(databases: Databases) -> None:
    user_id = await ready_person(databases.app, telegram_user_id=None)
    await add_email(databases.app, user_id, EMAIL)
    async with talk(databases.app) as chat:
        refused = await chat.ava.delete(f"/v1/people/{user_id}/email", headers=headers())
    assert refused.status_code == 409
    assert await _has_a_way_in(databases, user_id)


async def test_a_new_number_takes_over_from_the_old_one(databases: Databases) -> None:
    user_id, old_lid = await connected_person(databases.app, telegram_user_id=None)
    new = new_lid()
    async with talk(databases.app) as chat:
        code = await chat.new_code(user_id)
        await chat.say(new, f"HUBUNGKAN {code}")
        await chat.say(new, "ya")
        await chat.say(old_lid, f"HUBUNGKAN {code}")  # the old number's say-so (bug 138)
        from_the_new = await chat.say(new, "kopi 35rb")
        from_the_old = await chat.say(old_lid, "halo")
    assert "Rp35.000" in from_the_new[-1]
    assert is_agreement(from_the_old, "id")  # a stranger's chat again
