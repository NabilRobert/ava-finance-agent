"""The reminder that a WhatsApp-only person's holdings are deleted a day from now (D119): with
their next reply, once, and never for a deletion that is further off, undone or told."""

import uuid
from collections.abc import AsyncGenerator
from datetime import timedelta

import pytest

from bot.holding_deletion_lines import DELETION_LINES
from whatsapp.asset_lines import WHATSAPP_ASSET_LINES

from ..conftest import Databases
from ..support.ava_client import headers
from ..support.holding_fixtures import deletion_due_in
from ..support.whatsapp_assets import add_two_golds, switch_assets_on
from ..support.whatsapp_people import connected_person
from ..support.whatsapp_talk import Talk, talk

_, _, AFTER_THE_DATE = WHATSAPP_ASSET_LINES["id"].deletion_reminder.partition("{date}")
REMINDER_END = AFTER_THE_DATE.format(undo="urungkan")
TOMORROW = timedelta(hours=20)
TYPED_STEPS = ("aset mati", "2", "ya", "HAPUS")


def _is_reminded(replies: list[str]) -> bool:
    return any(reply.endswith(REMINDER_END) for reply in replies)


@pytest.fixture
async def chat(databases: Databases) -> AsyncGenerator[Talk]:
    async with talk(databases.app, is_assets_open=True) as conversation:
        yield conversation


async def _asked_to_delete(
    databases: Databases, chat: Talk, telegram_user_id: int | None = None
) -> tuple[uuid.UUID, str]:
    """Someone who typed every step of deleting their two holdings, and their chat's LID."""
    user_id, lid = await connected_person(databases.app, telegram_user_id=telegram_user_id)
    await switch_assets_on(chat, user_id)
    await add_two_golds(databases, user_id)
    for text in TYPED_STEPS:
        await chat.say(lid, text)
    return user_id, lid


async def test_the_reply_the_day_before_reminds_them_once(databases: Databases, chat: Talk) -> None:
    user_id, lid = await _asked_to_delete(databases, chat)
    too_early = await chat.say(lid, "bantuan")
    await deletion_due_in(databases.owner, user_id, TOMORROW)
    first, second = await chat.say(lid, "bantuan"), await chat.say(lid, "bantuan")
    reminded = [_is_reminded(replies) for replies in (too_early, first, second)]
    assert reminded == [False, True, False]


async def test_undo_after_the_reminder_keeps_the_holdings(databases: Databases, chat: Talk) -> None:
    user_id, lid = await _asked_to_delete(databases, chat)
    await deletion_due_in(databases.owner, user_id, TOMORROW)
    assert _is_reminded(await chat.say(lid, "bantuan"))
    assert await chat.say(lid, "urungkan") == [DELETION_LINES["id"].undone]


async def test_an_undone_deletion_is_never_reminded_of(databases: Databases, chat: Talk) -> None:
    user_id, lid = await _asked_to_delete(databases, chat)
    await deletion_due_in(databases.owner, user_id, TOMORROW)
    await chat.say(lid, "urungkan")
    assert not _is_reminded(await chat.say(lid, "bantuan"))


async def test_a_reminder_that_could_not_be_sent_comes_with_the_next_reply(
    databases: Databases, chat: Talk
) -> None:
    user_id, lid = await _asked_to_delete(databases, chat)
    await deletion_due_in(databases.owner, user_id, TOMORROW)
    chat.waha.is_down = True
    await chat.say(lid, "bantuan")
    chat.waha.is_down = False
    assert _is_reminded(await chat.say(lid, "bantuan"))


async def test_a_deletion_started_over_is_reminded_of_again(
    databases: Databases, chat: Talk
) -> None:
    user_id, lid = await _asked_to_delete(databases, chat)
    await deletion_due_in(databases.owner, user_id, TOMORROW)
    await chat.say(lid, "bantuan")
    path = f"/v1/people/{user_id}/holdings/deletion"
    assert (await chat.ava.post(path, headers=headers())).is_success
    await deletion_due_in(databases.owner, user_id, TOMORROW)
    assert _is_reminded(await chat.say(lid, "bantuan"))


async def test_a_receipt_for_an_older_deletion_leaves_the_new_one_owed(
    databases: Databases, chat: Talk
) -> None:
    user_id, lid = await _asked_to_delete(databases, chat)
    await deletion_due_in(databases.owner, user_id, TOMORROW)
    path = f"/v1/people/{user_id}/whatsapp/notices"
    read = (await chat.ava.get(path, headers=headers())).json()
    await deletion_due_in(databases.owner, user_id, TOMORROW / 2)  # asked again since
    told = await chat.ava.post(f"{path}/told", json=read["told"], headers=headers())
    assert told.is_success
    assert _is_reminded(await chat.say(lid, "bantuan"))


async def test_someone_with_telegram_is_reminded_there_instead(
    databases: Databases, chat: Talk
) -> None:
    user_id, lid = await _asked_to_delete(databases, chat, telegram_user_id=6464)
    await deletion_due_in(databases.owner, user_id, TOMORROW)
    assert not _is_reminded(await chat.say(lid, "bantuan"))
