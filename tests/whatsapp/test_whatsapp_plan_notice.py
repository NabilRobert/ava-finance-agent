"""The admin's decision comes with the next WhatsApp reply, once (D134), also to someone with
Telegram, who was told there at once (D141)."""

from collections.abc import AsyncGenerator
from datetime import UTC, datetime

import pytest
from sqlalchemy import update

from ava.content.tables import users
from ava.payments.admin_filters import admins_day
from ava.plans.unpaid_decision import NOTICE
from bot.frozen_lines import still_frozen
from bot.plan_lines import PLAN_LINES, rejected_text, returned_text, written_day
from whatsapp.words import WORDS, Word

from ..conftest import Databases
from ..support.plan_chats import REASON, PayingPerson
from ..support.plans import move_join_day
from ..support.whatsapp_people import connected_person
from ..support.whatsapp_talk import Talk, talk

ID = PLAN_LINES["id"]
HELP = WORDS[Word.HELP]["id"][0]
PAST_THE_FREE_MONTH = datetime(2026, 10, 2, tzinfo=UTC)  # its free month ended 1 November
THEIR_ZONE = UTC  # connected_person sets none, and the table's own is UTC
SENT_BACK_AT = datetime(2027, 4, 1, 18, tzinfo=UTC)  # already 2 April in Jakarta
SENT_BACK = returned_text("id", 1, "2027-04-02")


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


@pytest.mark.parametrize("is_undo", [True, False])
async def test_a_refused_payment_names_the_new_deletion_day_while_frozen(
    databases: Databases, chat: Talk, is_undo: bool
) -> None:
    """Long frozen, so 7 days from now (D160)."""
    person, lid = await _whatsapp_only(databases)
    await move_join_day(databases, person.payer.user_id, PAST_THE_FREE_MONTH)
    if is_undo:
        await person.is_approved()
        await person.is_undone()
    else:
        await person.is_rejected()
    day = (datetime.now(THEIR_ZONE).date() + NOTICE).isoformat()
    said = await chat.say(lid, HELP)
    notice = said.index(ID.undone if is_undo else rejected_text("id", REASON))
    assert [said[notice + 1]] == still_frozen("id", "whatsapp", day)
    assert written_day(day, "id") in said[notice + 1]


async def test_a_refused_payment_names_no_deletion_day_in_the_free_month(
    databases: Databases, chat: Talk
) -> None:
    person, lid = await _whatsapp_only(databases)
    await person.is_rejected()
    assert not [each for each in await chat.say(lid, HELP) if "dibekukan" in each]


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


async def test_someone_with_telegram_is_told_here_too_once(
    databases: Databases, chat: Talk
) -> None:
    user_id, lid = await connected_person(databases.app)
    code = await PayingPerson(databases, user_id).is_approved()
    first, second = await chat.say(lid, HELP), await chat.say(lid, HELP)
    assert f"PAKET {code}" in first
    assert ID.approved not in second


async def test_someone_with_telegram_is_told_nothing_else_here(
    databases: Databases, chat: Talk
) -> None:
    user_id, lid = await connected_person(databases.app)
    await PayingPerson(databases, user_id).is_rejected()
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users)
            .where(users.c.user_id == user_id)
            .values(freeze_notice_due_at=datetime.now(UTC))
        )
    answered = await chat.say(lid, HELP)
    assert answered[0] == rejected_text("id", REASON)
    assert len(answered) == 2  # and the help itself


async def test_an_undo_is_told_and_how_to_write_to_us(databases: Databases, chat: Talk) -> None:
    person, lid = await _whatsapp_only(databases)
    await person.is_on()
    await person.is_undone()
    first, second = await chat.say(lid, HELP), await chat.say(lid, HELP)
    assert ID.undone in first
    assert "“lapor”" in ID.undone
    assert ID.undone not in second


async def test_a_return_is_told_once_with_the_admins_day(databases: Databases, chat: Talk) -> None:
    person, lid = await _whatsapp_only(databases)
    await person.is_on()
    await person.is_returned(SENT_BACK_AT)
    first, second = await chat.say(lid, HELP), await chat.say(lid, HELP)
    assert "2 April 2027" in SENT_BACK
    assert first.count(SENT_BACK) == 1
    assert SENT_BACK not in second


@pytest.mark.parametrize("is_undone_first", [True, False])
async def test_an_undo_and_a_return_before_their_next_reply_are_both_told(
    databases: Databases, chat: Talk, is_undone_first: bool
) -> None:
    person, lid = await _whatsapp_only(databases)
    await person.is_on()
    if is_undone_first:
        await person.is_undone()
    await person.is_returned(SENT_BACK_AT)
    if not is_undone_first:
        await person.is_undone()
    said = await chat.say(lid, HELP)
    assert said.index(ID.undone) < said.index(SENT_BACK)


async def test_a_return_is_still_told_after_they_switch_the_plan_on(
    databases: Databases, chat: Talk
) -> None:
    person, lid = await _whatsapp_only(databases)
    today = datetime.now(UTC)  # before the plan would begin by itself
    await person.is_approved()
    await person.is_returned(today)
    await person.switches_on()
    said = await chat.say(lid, HELP)
    assert returned_text("id", 1, admins_day(today).isoformat()) in said
    assert ID.approved not in said


async def test_a_return_that_could_not_be_sent_stays_owed(databases: Databases, chat: Talk) -> None:
    person, lid = await _whatsapp_only(databases)
    await person.is_on()
    await person.is_returned(SENT_BACK_AT)
    chat.waha.is_down = True
    await chat.say(lid, HELP)
    chat.waha.is_down = False
    assert SENT_BACK in await chat.say(lid, HELP)


async def test_someone_with_telegram_is_told_of_a_return_here_too(
    databases: Databases, chat: Talk
) -> None:
    user_id, lid = await connected_person(databases.app)
    person = PayingPerson(databases, user_id)
    await person.is_on()
    await person.is_returned(SENT_BACK_AT)
    first, second = await chat.say(lid, HELP), await chat.say(lid, HELP)
    assert SENT_BACK in first
    assert SENT_BACK not in second


async def test_without_an_email_paket_says_to_add_one(databases: Databases, chat: Talk) -> None:
    _, lid = await _whatsapp_only(databases)
    assert ID.needs_email.format(web="web") in (await chat.say(lid, "paket"))[-1]


async def test_without_a_username_paket_says_to_choose_one(
    databases: Databases, chat: Talk
) -> None:
    person, lid = await _whatsapp_only(databases)
    await person.has_email()
    await person.has_username(None)
    said = "\n".join(await chat.say(lid, "paket"))  # the username notice may follow
    assert ID.needs_username in said
