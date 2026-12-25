"""Telegram says Yosan is on WhatsApp too: /help and /web carry Yosan's chat link while it has
a WhatsApp number, so nobody has to save the number, and tell someone not connected yet to
connect first, since a greeting from an unknown WhatsApp would open a new account there."""

from collections.abc import AsyncGenerator
from pathlib import Path

import httpx
import pytest

from ava_client.whatsapp import WhatsApp
from bot.lines_en import EN

from ..conftest import Databases
from ..support.bot_conversation import Conversation, talk_to_bot
from ..support.whatsapp_people import connect_directly

NUMBER = "628000000001"
CHAT = f"https://wa.me/{NUMBER}"
ON_WHATSAPP = EN.whatsapp_too.format(link=CHAT)


@pytest.fixture
async def talk(
    databases: Databases, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> AsyncGenerator[Conversation]:
    monkeypatch.setenv("AVA_WHATSAPP_NUMBER", NUMBER)
    async with talk_to_bot(databases, tmp_path) as conversation:
        await conversation.agree_and_set_up()
        yield conversation


async def _seen_without_a_number(databases: Databases, tmp_path: Path, command: str) -> str:
    async with talk_to_bot(databases, tmp_path) as conversation:
        await conversation.agree_and_set_up()
        await conversation.person.say(command)
        return conversation.seen()[-1]


async def test_help_mentions_whatsapp_with_its_chat_link_while_a_number_is_set(
    talk: Conversation,
) -> None:
    await talk.person.say("/help")
    assert ON_WHATSAPP in talk.seen()[-1]


async def test_help_mentions_whatsapp_only_when_a_number_is_set(
    databases: Databases, tmp_path: Path
) -> None:
    help_seen = await _seen_without_a_number(databases, tmp_path, "/help")
    assert help_seen.startswith(EN.help_intro)
    assert "WhatsApp" not in help_seen


async def test_help_tells_someone_not_connected_to_connect_through_web_first(
    talk: Conversation,
) -> None:
    await talk.person.say("/help")
    assert talk.seen()[-1].endswith(f"{ON_WHATSAPP}\n{EN.whatsapp_connect_first_help}")


async def test_help_for_someone_connected_gives_only_the_chat_link(talk: Conversation) -> None:
    await connect_directly(talk.databases.app, await talk.user_id(), "111222333@lid")
    await talk.person.say("/help")
    assert talk.seen()[-1].endswith(ON_WHATSAPP)


async def test_help_still_answers_when_whatsapp_cannot_be_looked_up(
    talk: Conversation, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def failing(*_: object) -> dict[str, object]:
        raise httpx.ConnectError("Ava is restarting")

    monkeypatch.setattr(WhatsApp, "connection", failing)
    await talk.person.say("/help")
    assert talk.seen()[-1].startswith(EN.help_intro)
    assert "WhatsApp" not in talk.seen()[-1]


async def test_web_says_yosan_is_on_whatsapp_too_and_points_to_the_button(
    talk: Conversation,
) -> None:
    await talk.person.say("/web")
    assert talk.seen()[-1].endswith(f"{ON_WHATSAPP}\n{EN.whatsapp_connect_first_web}")


async def test_web_mentions_whatsapp_only_when_a_number_is_set(
    databases: Databases, tmp_path: Path
) -> None:
    web_seen = await _seen_without_a_number(databases, tmp_path, "/web")
    assert "#signin=" in web_seen
    assert "WhatsApp" not in web_seen
