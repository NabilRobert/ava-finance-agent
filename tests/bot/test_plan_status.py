""" "paket" on Telegram (D134): the plan, what is left, and the next step for every state."""

from collections.abc import AsyncGenerator
from pathlib import Path

import pytest

from ava_client.payments import PlanJson
from bot.plan_chat import what_is_left
from bot.plan_lines import PLAN_LINES, approved_text

from ..conftest import Databases
from ..support.bot_conversation import Conversation, talk_to_bot
from ..support.payments import FAKE_NAME, FAKE_NUMBER
from ..support.plan_chats import REASON, PayingPerson

EN = PLAN_LINES["en"]


@pytest.fixture
async def talk(databases: Databases, tmp_path: Path) -> AsyncGenerator[Conversation]:
    async with talk_to_bot(databases, tmp_path, is_paying=True) as conversation:
        await conversation.agree_and_set_up()
        yield conversation


@pytest.fixture
async def person(talk: Conversation) -> PayingPerson:
    return PayingPerson(talk.databases, await talk.user_id())


async def _asks(talk: Conversation, text: str = "paket") -> str:
    before = len(talk.seen())
    await talk.person.say(text)
    return "\n".join(talk.seen()[before:])


async def test_it_names_the_plan_and_what_is_left(talk: Conversation) -> None:
    said = await _asks(talk)
    left = [EN.left_today.format(questions=3), EN.left_receipts.format(receipts=10)]
    assert said.startswith("\n".join([EN.on_gratis, *left]))


async def test_once_paid_it_says_until_when_and_how_to_renew(
    talk: Conversation, person: PayingPerson
) -> None:
    await talk.person.say(f"PAKET {await person.is_approved()}")
    said = await _asks(talk)
    assert said.startswith(EN.on_paid.partition("{day}")[0])
    assert "300 AI questions and" in said
    assert EN.to_renew.format(web="/web") in said


async def test_without_an_email_it_says_to_add_one_first(talk: Conversation) -> None:
    assert EN.needs_email.format(web="/web") in await _asks(talk)


async def test_a_waiting_payment_says_where_the_account_is_and_never_the_account(
    talk: Conversation, person: PayingPerson
) -> None:
    await person.signs_up()
    said = await _asks(talk)
    assert "Rp40.000" in said and "“/web”" in said
    assert FAKE_NUMBER not in said and FAKE_NAME not in said


async def test_a_rejection_gives_the_reason(talk: Conversation, person: PayingPerson) -> None:
    await person.is_rejected()
    assert REASON in await _asks(talk)


async def test_an_approval_gives_the_code_on_its_own(
    talk: Conversation, person: PayingPerson
) -> None:
    code = await person.is_approved()
    await _asks(talk)
    assert f"PAKET {code}" in talk.seen()


async def test_saying_it_was_paid_asks_for_the_photo(
    talk: Conversation, person: PayingPerson
) -> None:
    await person.signs_up()
    assert await _asks(talk, "sudah transfer") == EN.send_photo


async def test_saying_a_bill_was_paid_stays_an_entry(
    talk: Conversation, person: PayingPerson
) -> None:
    await person.signs_up()
    assert "200.000" in await _asks(talk, "sudah bayar listrik 200rb")


async def test_paket_can_still_name_a_waiting_amount(talk: Conversation) -> None:
    await talk.person.say("25rb")
    assert "25.000" in await _asks(talk)


@pytest.mark.parametrize("is_paying", [True, False])
async def test_help_names_it_only_while_plans_are_on(
    databases: Databases, tmp_path: Path, is_paying: bool
) -> None:
    async with talk_to_bot(databases, tmp_path, is_paying=is_paying) as conversation:
        await conversation.agree_and_set_up()
        assert (EN.help in await _asks(conversation, "/help")) is is_paying


def test_a_used_up_month_still_shows_the_questions_left_today() -> None:
    used_up: PlanJson = {
        "plan": "pribadi",
        "reason": "paid",
        "ends_on": "2027-01-31",
        "questions": {"used": 300, "left": 0, "back_on": "2027-01-01"},
        "questions_today": {"used": 1, "left": 2, "back_on": "2026-12-29"},
        "receipts": {"used": 0, "left": 50, "back_on": "2027-01-01"},
    }
    assert what_is_left(EN, used_up)[0] == EN.left_today.format(questions=2)


def test_an_approval_says_the_plan_runs_without_the_code_and_until_when() -> None:
    text = approved_text("en", "48213", "2027-04-10", "2027-05-09")
    assert text.split("\n\n")[1:] == [
        "PAKET 48213",
        "Even without it, your plan runs by itself from 10 April 2027 to 9 May 2027.",
    ]
