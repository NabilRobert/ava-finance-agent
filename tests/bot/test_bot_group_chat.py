"""The bot answers in private chats only (src/bot/app.py: build_dispatcher). In a group,
everyone would see one person's sign-in link and money, and could tap their buttons."""

from collections.abc import AsyncGenerator
from pathlib import Path

import pytest
from aiogram.types import Chat

from tests.conftest import Databases
from tests.support.bot_conversation import Conversation, talk_to_bot
from tests.support.fake_telegram import last_buttons, texts_to

GROUP = Chat(id=-1001234, type="supergroup", title="Family")


@pytest.fixture
async def talk(databases: Databases, tmp_path: Path) -> AsyncGenerator[Conversation]:
    async with talk_to_bot(databases, tmp_path) as conversation:
        await conversation.agree_and_set_up()
        yield conversation


async def test_web_in_a_group_posts_no_signin_link(talk: Conversation) -> None:
    talk.person.chat = GROUP
    await talk.person.say("/web")
    assert texts_to(talk.session, GROUP.id) == []


async def test_web_in_a_private_chat_still_sends_the_link(talk: Conversation) -> None:
    await talk.person.say("/web")
    assert any("#signin=" in text for text in talk.seen())


async def test_an_entry_in_a_group_makes_no_draft(talk: Conversation) -> None:
    talk.person.chat = GROUP
    await talk.person.say("kopi 35rb")
    assert texts_to(talk.session, GROUP.id) == []


async def test_a_tap_on_a_message_in_a_group_does_nothing(talk: Conversation) -> None:
    await talk.person.say("kopi 35rb")
    save = last_buttons(talk.session)[0]
    talk.person.chat = GROUP  # the same button, tapped where the message sits in a group
    sent_before = len(talk.session.sent)
    await talk.person.tap(save)
    assert talk.session.sent[sent_before:] == []
