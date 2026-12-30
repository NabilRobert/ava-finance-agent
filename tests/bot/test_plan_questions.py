"""Plan questions on Telegram (D147): the approved answer for each topic, read by code.
Telegram names no price, amount or code (D140), so prices and paying point to the web."""

from collections.abc import AsyncGenerator
from pathlib import Path

import pytest

from bot.plan_lines import PLAN_LINES
from bot.telegram_plan_lines import TELEGRAM_PLAN_LINES, pay_elsewhere_text

from ..conftest import Databases
from ..support.ava_client import OPERATOR_CONTACT
from ..support.bot_conversation import Conversation, talk_to_bot
from ..support.plan_answer_lines import opening
from ..support.plan_chats import PayingPerson

EN = PLAN_LINES["en"]
PRICES_ON_WEB = opening("en", "price/per_length", "telegram")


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
    assert PRICES_ON_WEB in said
    assert "Rp" not in said


async def test_renewing_while_paid_says_how_and_is_no_entry(
    talk: Conversation, person: PayingPerson
) -> None:
    await person.is_on()
    said = await _asks(talk, "extend my plan 3 months")
    assert opening("en", "renew/how") in said
    assert "Rp" not in said


async def test_a_short_payment_asked_about_is_answered_and_is_no_entry(
    talk: Conversation, person: PayingPerson
) -> None:
    await person.is_on()
    said = await _asks(talk, "I paid 5k less, what now")  # a draft of 5,000 (bug 202)
    assert opening("en", "payment_problem/wrong_amount") in said
    assert "Rp" not in said


async def test_signing_up_in_the_free_month_says_the_way_to_pribadi(
    talk: Conversation, person: PayingPerson
) -> None:
    await person.can_sign_up()
    assert EN.to_go_on.format(web="/web") in await _asks(talk, "upgrade to pribadi")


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
    assert opening("en", "money_back/how") in said
    assert OPERATOR_CONTACT in said


async def test_stopping_in_the_free_month_says_plans_do_not_renew(talk: Conversation) -> None:
    """Just joined: their own free month (D160). Someone past it with nothing paid is frozen
    for not paying, so the chat never reaches this question for them."""
    said = await _asks(talk, "cancel my subscription")
    assert opening("en", "stop/cancel", "free_month") in said


async def test_the_code_names_no_code_before_an_approval(talk: Conversation) -> None:
    said = await _asks(talk, "plan code")
    assert opening("en", "code/where", "telegram") in said
    assert "PAKET" not in said


@pytest.mark.parametrize("text", ["perpanjang stnk", "langganan netflix"])
async def test_something_else_named_gets_no_plan_answer(talk: Conversation, text: str) -> None:
    said = await _asks(talk, text)
    assert PRICES_ON_WEB not in said
    assert EN.to_go_on.format(web="/web") not in said


async def test_while_plans_are_off_a_plan_question_gets_no_plan_answer(
    databases: Databases, tmp_path: Path
) -> None:
    async with talk_to_bot(databases, tmp_path, is_paying=False) as conversation:
        await conversation.agree_and_set_up()
        said = await _asks(conversation, "how much is the pribadi plan")
    assert PRICES_ON_WEB not in said
