"""On Telegram, the message right after a plan answer (D147): the menu's topics as buttons, a
follow-up with a length (R22) and thanks. Telegram names no price (D140), so a length's
follow-up points to the web as the price answer does."""

from collections.abc import AsyncGenerator
from pathlib import Path

import pytest

from ava.parsing.plan_questions import PlanTopic
from bot.button_data import PickPlanTopic
from bot.plan_answers import texts_for
from bot.plan_lines import PLAN_LINES
from bot.telegram_plan_lines import pay_elsewhere_text

from ..conftest import Databases
from ..support.bot_conversation import Conversation, talk_to_bot
from ..support.fake_telegram import last_buttons
from ..support.plan_answer_lines import opening
from ..support.plan_chats import PayingPerson

PRICES_ON_WEB = opening("en", "price/per_length", "telegram")
MENU = texts_for("en").menu


@pytest.fixture
async def talk(databases: Databases, tmp_path: Path) -> AsyncGenerator[Conversation]:
    async with talk_to_bot(databases, tmp_path, is_paying=True) as conversation:
        await conversation.agree_and_set_up()
        yield conversation


async def _asks(talk: Conversation, text: str) -> str:
    before = len(talk.seen())
    await talk.person.say(text)
    return "\n".join(talk.seen()[before:])


async def test_the_menu_shows_its_topics_as_buttons_under_its_first_and_last_lines(
    talk: Conversation,
) -> None:
    said = await _asks(talk, "yosan plan")
    assert said.endswith(f"{MENU.intro}\n{MENU.outro}")
    topics = [PlanTopic(item.topic) for item in MENU.items]
    assert last_buttons(talk.session) == [PickPlanTopic(topic=topic).pack() for topic in topics]


async def test_a_menu_button_gives_its_topics_answer(talk: Conversation) -> None:
    await _asks(talk, "yosan plan")
    before = len(talk.seen())
    await talk.person.tap(PickPlanTopic(topic=PlanTopic.HOW_TO_PAY).pack())
    assert pay_elsewhere_text("en", has_whatsapp=False) in talk.seen()[before:]


async def test_signing_up_from_the_menu_on_pribadi_is_renewing(talk: Conversation) -> None:
    await PayingPerson(talk.databases, await talk.user_id()).is_on()
    await _asks(talk, "yosan plan")
    before = len(talk.seen())
    await talk.person.tap(PickPlanTopic(topic=PlanTopic.SIGN_UP).pack())
    assert PLAN_LINES["en"].to_renew.format(web="/web") in talk.seen()[before:]


async def test_a_length_right_after_the_price_points_to_the_web(talk: Conversation) -> None:
    await _asks(talk, "how much is the pribadi plan")
    said = await _asks(talk, "what about 6 months?")
    assert PRICES_ON_WEB in said
    assert "Rp" not in said


async def test_thanks_after_a_plan_answer_gets_the_one_line(talk: Conversation) -> None:
    await _asks(talk, "how much is the pribadi plan")
    assert "You're welcome!" in await _asks(talk, "thanks!")
