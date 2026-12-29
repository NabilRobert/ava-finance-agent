"""Plan questions on Telegram (D147): one answer per topic, read by code. Telegram names no
price, amount or code (D140), so prices and paying point to the web."""

from collections.abc import AsyncGenerator
from pathlib import Path

import pytest

from bot.plan_lines import PLAN_LINES
from bot.plan_question_lines import PLAN_QUESTION_LINES
from bot.telegram_plan_lines import TELEGRAM_PLAN_LINES, pay_elsewhere_text

from ..conftest import Databases
from ..support.ava_client import OPERATOR_CONTACT
from ..support.bot_conversation import Conversation, talk_to_bot
from ..support.plan_chats import PayingPerson

EN, ASKED = PLAN_LINES["en"], PLAN_QUESTION_LINES["en"]


@pytest.fixture
async def talk(databases: Databases, tmp_path: Path) -> AsyncGenerator[Conversation]:
    async with talk_to_bot(databases, tmp_path, is_paying=True) as conversation:
        await conversation.agree_and_set_up()
        yield conversation


@pytest.fixture
async def person(talk: Conversation) -> PayingPerson:
    return PayingPerson(talk.databases, await talk.user_id())


async def _asks(talk: Conversation, text: str) -> str:
    before = len(talk.seen())
    await talk.person.say(text)
    return "\n".join(talk.seen()[before:])


@pytest.mark.parametrize("text", ["how much is the pribadi plan", "brp harga paket 3 bulan"])
async def test_a_price_question_points_to_the_web_and_names_no_price(
    talk: Conversation, text: str
) -> None:
    said = await _asks(talk, text)
    assert ASKED.prices_on_web.format(web="/web") in said
    assert "Rp" not in said


async def test_renewing_while_paid_says_how_and_is_no_entry(
    talk: Conversation, person: PayingPerson
) -> None:
    await person.is_on()
    said = await _asks(talk, "extend my plan 3 months")
    assert EN.to_renew.format(web="/web") in said


async def test_signing_up_from_gratis_says_the_way_to_pribadi(
    talk: Conversation, person: PayingPerson
) -> None:
    await person.can_sign_up()
    assert EN.to_sign_up.format(web="/web") in await _asks(talk, "upgrade to pribadi")


@pytest.mark.parametrize("text", ["how to pay for my plan", "nomor rekening yosan"])
async def test_how_to_pay_says_where_to_pay_instead(talk: Conversation, text: str) -> None:
    said = await _asks(talk, text)
    assert pay_elsewhere_text("en", has_whatsapp=False) in said


async def test_with_a_request_open_paying_says_its_next_step_without_the_amount(
    talk: Conversation, person: PayingPerson
) -> None:
    await person.signs_up()
    said = await _asks(talk, "where do i pay for my plan")
    assert TELEGRAM_PLAN_LINES["en"].to_pay.format(months=1, web="/web") in said
    assert "Rp" not in said


async def test_money_back_gives_the_days_and_the_operators_contact(talk: Conversation) -> None:
    said = await _asks(talk, "refund")
    assert ASKED.money_back.format(days=7) in said
    assert ASKED.contact.format(contact=OPERATOR_CONTACT) in said


async def test_stopping_on_gratis_says_there_is_nothing_to_stop(talk: Conversation) -> None:
    assert ASKED.stop_gratis in await _asks(talk, "cancel my subscription")


async def test_the_code_names_no_code_before_an_approval(talk: Conversation) -> None:
    assert ASKED.code_after_approval in await _asks(talk, "plan code")


@pytest.mark.parametrize("text", ["perpanjang stnk", "langganan netflix"])
async def test_something_else_named_gets_no_plan_answer(talk: Conversation, text: str) -> None:
    said = await _asks(talk, text)
    assert ASKED.prices_on_web.format(web="/web") not in said
    assert EN.to_sign_up.format(web="/web") not in said


async def test_while_plans_are_off_a_plan_question_gets_no_plan_answer(
    databases: Databases, tmp_path: Path
) -> None:
    async with talk_to_bot(databases, tmp_path, is_paying=False) as conversation:
        await conversation.agree_and_set_up()
        said = await _asks(conversation, "how much is the pribadi plan")
    assert ASKED.prices_on_web.format(web="/web") not in said
