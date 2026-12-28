"""The admin's decision reaches a WhatsApp-only person with their next reply, once (D134).
Someone with Telegram is told there, at once."""

from collections.abc import AsyncGenerator

import pytest

from bot.plan_lines import PLAN_LINES, rejected_text
from whatsapp.words import WORDS, Word

from ..conftest import Databases
from ..support.plan_chats import REASON, PayingPerson
from ..support.whatsapp_people import connected_person
from ..support.whatsapp_talk import Talk, talk

ID = PLAN_LINES["id"]
HELP = WORDS[Word.HELP]["id"][0]


@pytest.fixture
async def chat(databases: Databases) -> AsyncGenerator[Talk]:
    async with talk(databases.app, is_paying=True) as opened:
        yield opened


async def _whatsapp_only(databases: Databases) -> tuple[PayingPerson, str]:
    user_id, lid = await connected_person(databases.app, telegram_user_id=None)
    return PayingPerson(databases, user_id), lid


async def test_an_approval_comes_once_with_the_code_alone(databases: Databases, chat: Talk) -> None:
    person, lid = await _whatsapp_only(databases)
    code = await person.is_approved()
    first, second = await chat.say(lid, HELP), await chat.say(lid, HELP)
    start = first.index(ID.approved)  # below yesterday's summary
    assert first[start + 1] == f"PAKET {code}"
    assert first[start + 2].startswith(ID.starts_by_itself.partition("{day}")[0])
    assert ID.approved not in second


async def test_a_rejection_comes_with_its_reason(databases: Databases, chat: Talk) -> None:
    person, lid = await _whatsapp_only(databases)
    await person.is_rejected()
    assert rejected_text("id", REASON) in await chat.say(lid, HELP)


async def test_asking_first_says_it_only_once(databases: Databases, chat: Talk) -> None:
    person, lid = await _whatsapp_only(databases)
    code = await person.is_approved()
    said = await chat.say(lid, "paket")
    assert said.count(f"PAKET {code}") == 1
    assert len(said) == len(set(said))


async def test_sending_the_code_first_leaves_nothing_owed(databases: Databases, chat: Talk) -> None:
    person, lid = await _whatsapp_only(databases)
    code = await person.is_approved()
    said = await chat.say(lid, f"PAKET {code}")
    assert ID.approved not in said
    assert said[-1].startswith(ID.active.partition("{day}")[0])


async def test_a_reply_that_could_not_be_sent_leaves_it_owed(
    databases: Databases, chat: Talk
) -> None:
    person, lid = await _whatsapp_only(databases)
    await person.is_approved()
    chat.waha.is_down = True
    await chat.say(lid, HELP)
    chat.waha.is_down = False
    assert ID.approved in await chat.say(lid, HELP)


async def test_someone_with_telegram_is_not_told_here_too(databases: Databases, chat: Talk) -> None:
    user_id, lid = await connected_person(databases.app)
    await PayingPerson(databases, user_id).is_approved()
    assert ID.approved not in await chat.say(lid, HELP)


async def test_without_an_email_paket_says_to_add_one(databases: Databases, chat: Talk) -> None:
    _, lid = await _whatsapp_only(databases)
    assert ID.needs_email.format(web="web") in (await chat.say(lid, "paket"))[-1]
