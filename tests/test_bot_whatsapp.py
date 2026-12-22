"""Connecting WhatsApp from Telegram (D71, W3): a button under /web's link gives a code and
the wa.me link that sends it, while Yosan has a number and the person hasn't connected."""

from collections.abc import AsyncGenerator
from pathlib import Path

import httpx
import pytest
from sqlalchemy import func, select

from ava.content.whatsapp_tables import whatsapp_connect_codes
from ava_client.whatsapp import WhatsApp
from bot.lines_en import EN
from bot.whatsapp_connect import ConnectWhatsApp
from tests.conftest import Databases
from tests.support.bot_conversation import Conversation, talk_to_bot
from tests.support.fake_telegram import last_buttons
from tests.support.whatsapp_people import connect_directly

NUMBER = "628000000001"
BUTTON = ConnectWhatsApp().pack()


@pytest.fixture
async def talk(
    databases: Databases, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> AsyncGenerator[Conversation]:
    monkeypatch.setenv("AVA_WHATSAPP_NUMBER", NUMBER)
    async with talk_to_bot(databases, tmp_path) as conversation:
        await conversation.agree_and_set_up()
        yield conversation


async def test_web_offers_to_connect_whatsapp(talk: Conversation) -> None:
    await talk.person.say("/web")
    copy_code, connect = last_buttons(talk.session)
    assert copy_code == "None"  # Copy code copies text, so it carries no callback data
    assert connect == BUTTON


async def test_the_button_gives_a_code_and_the_link_that_sends_it(talk: Conversation) -> None:
    await talk.person.say("/web")
    await talk.person.tap(BUTTON)
    async with talk.databases.app.connect() as connection:
        codes = await connection.scalar(select(func.count()).select_from(whatsapp_connect_codes))
    reply = talk.seen()[-1]
    assert reply.startswith(EN.whatsapp_code.split("{")[0])
    assert f"https://wa.me/{NUMBER}?text=HUBUNGKAN%20" in reply
    assert codes == 1


async def test_web_offers_nothing_once_whatsapp_is_connected(talk: Conversation) -> None:
    await connect_directly(talk.databases.app, await talk.user_id(), "111222333@lid")
    await talk.person.say("/web")
    assert BUTTON not in last_buttons(talk.session)


async def test_web_offers_nothing_while_yosan_has_no_whatsapp_number(
    databases: Databases, tmp_path: Path
) -> None:
    async with talk_to_bot(databases, tmp_path) as conversation:
        await conversation.agree_and_set_up()
        await conversation.person.say("/web")
    assert BUTTON not in last_buttons(conversation.session)


async def test_web_still_sends_its_link_when_whatsapp_cannot_be_looked_up(
    talk: Conversation, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def failing(*_: object) -> dict[str, object]:
        raise httpx.ConnectError("Ava is restarting")

    monkeypatch.setattr(WhatsApp, "connection", failing)
    await talk.person.say("/web")
    assert "#signin=" in talk.seen()[-1]
    assert BUTTON not in last_buttons(talk.session)
