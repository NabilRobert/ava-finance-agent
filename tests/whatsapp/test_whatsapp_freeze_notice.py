"""A WhatsApp-only person hears that their account was paused or unpaused with their next
reply (D102, D117), once, and never beside a refusal that already says it."""

import uuid

from ava.metadata.vocabulary import ApprovalStatus
from bot.lines_id import ID as BOT_ID

from ..conftest import Databases
from ..support.ava_client import admin_headers
from ..support.whatsapp_people import connected_person, set_status
from ..support.whatsapp_talk import Talk, talk

REASON = "asked by email on 20 December"


async def _freeze(chat: Talk, user_id: uuid.UUID) -> None:
    path = f"/v1/admin/people/{user_id}/freeze"
    answer = await chat.ava.post(path, json={"reason": REASON}, headers=admin_headers())
    assert answer.status_code == 200


async def _unfreeze(chat: Talk, user_id: uuid.UUID) -> None:
    path = f"/v1/admin/people/{user_id}/unfreeze"
    assert (await chat.ava.post(path, headers=admin_headers())).status_code == 200


async def test_a_refused_entry_says_the_pause_once_and_answers_the_notice(
    databases: Databases,
) -> None:
    user_id, lid = await connected_person(databases.app, telegram_user_id=None)
    async with talk(databases.app) as chat:
        await _freeze(chat, user_id)
        refused = await chat.say(lid, "kopi 35rb")
        helped = await chat.say(lid, "bantuan")
    assert refused.count(BOT_ID.frozen) == 1
    assert BOT_ID.frozen not in helped  # the refusal told them


async def test_a_refused_question_says_the_pause_once(databases: Databases) -> None:
    user_id, lid = await connected_person(databases.app, telegram_user_id=None)
    async with talk(databases.app) as chat:
        await _freeze(chat, user_id)
        refused = await chat.say(lid, "berapa total kopi bulan ini?")
    assert refused.count(BOT_ID.frozen) == 1


async def test_a_word_that_still_works_brings_the_pause_above_its_answer(
    databases: Databases,
) -> None:
    user_id, lid = await connected_person(databases.app, telegram_user_id=None)
    async with talk(databases.app) as chat:
        await _freeze(chat, user_id)
        replies = await chat.say(lid, "bantuan")
    assert BOT_ID.frozen in replies
    assert replies.index(BOT_ID.frozen) < len(replies) - 1  # the help comes after it
    assert not any(REASON in reply for reply in replies)


async def test_the_next_reply_after_the_pause_ends_says_so_once(databases: Databases) -> None:
    user_id, lid = await connected_person(databases.app, telegram_user_id=None)
    async with talk(databases.app) as chat:
        await _freeze(chat, user_id)
        await chat.say(lid, "kopi 35rb")
        await _unfreeze(chat, user_id)
        first = await chat.say(lid, "kopi 35rb")
        second = await chat.say(lid, "teh 10rb")
    assert BOT_ID.unfrozen in first
    assert BOT_ID.unfrozen not in second


async def test_a_pause_that_ended_before_they_wrote_is_never_told(databases: Databases) -> None:
    user_id, lid = await connected_person(databases.app, telegram_user_id=None)
    async with talk(databases.app) as chat:
        await _freeze(chat, user_id)
        await _unfreeze(chat, user_id)
        replies = await chat.say(lid, "kopi 35rb")
    assert BOT_ID.frozen not in replies
    assert BOT_ID.unfrozen not in replies


async def test_someone_with_telegram_too_hears_nothing_here(databases: Databases) -> None:
    user_id, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        await _freeze(chat, user_id)
        replies = await chat.say(lid, "bantuan")
    assert BOT_ID.frozen not in replies  # their Telegram was told


async def test_a_blocked_person_hears_nothing_of_their_pause(databases: Databases) -> None:
    user_id, lid = await connected_person(databases.app, telegram_user_id=None)
    async with talk(databases.app) as chat:
        await _freeze(chat, user_id)
        await set_status(databases.app, user_id, ApprovalStatus.DECLINED)
        assert await chat.say(lid, "bantuan") == []


async def test_a_pause_waits_while_their_deletion_does(databases: Databases) -> None:
    """Someone deleting their account is only told how to undo it; the notice comes with
    their first real reply after the undo."""
    user_id, lid = await connected_person(databases.app, telegram_user_id=None)
    async with talk(databases.app) as chat:
        await chat.say(lid, "hapus data")
        await chat.say(lid, "ya")
        await _freeze(chat, user_id)
        waiting = await chat.say(lid, "bantuan")
        await chat.say(lid, "urungkan")
        after = await chat.say(lid, "bantuan")
    assert BOT_ID.frozen not in waiting
    assert BOT_ID.frozen in after


async def test_a_notice_whose_send_fails_is_not_repeated_but_the_refusal_says_it(
    databases: Databases,
) -> None:
    """Marked told as it is handed over, as every notice is; what a paused person tries
    next is refused with the same line, so the pause is never hidden."""
    user_id, lid = await connected_person(databases.app, telegram_user_id=None)
    async with talk(databases.app) as chat:
        await _freeze(chat, user_id)
        chat.waha.is_down = True
        await chat.say(lid, "bantuan")
        chat.waha.is_down = False
        helped = await chat.say(lid, "bantuan")
        refused = await chat.say(lid, "kopi 35rb")
    assert BOT_ID.frozen not in helped
    assert refused == [BOT_ID.frozen]
