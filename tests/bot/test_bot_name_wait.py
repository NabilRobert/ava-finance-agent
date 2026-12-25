"""On Telegram, a bare amount asks what it was for (D112), and the help word typed alone is
/help, as the fixed replies to small talk say."""

from collections.abc import AsyncGenerator
from pathlib import Path

import pytest
from aiogram.methods import SendMessage

from ava.content.tables import entry_drafts
from bot import layout
from bot.lines_en import EN

from ..conftest import Databases
from ..support.bot_conversation import Conversation, talk_to_bot
from ..support.fake_telegram import last_buttons


@pytest.fixture
async def talk(databases: Databases, tmp_path: Path) -> AsyncGenerator[Conversation]:
    async with talk_to_bot(databases, tmp_path) as conversation:
        await conversation.agree_and_set_up()
        yield conversation


async def test_a_bare_amount_asks_its_name_with_an_example_built_from_it(
    talk: Conversation,
) -> None:
    await talk.person.say("25rb")
    asked = talk.session.sent[-1]
    assert isinstance(asked, SendMessage) and asked.parse_mode == "HTML"  # the <b> is bold
    assert asked.text == (
        "25rb for what? Reply with its name, for example <b>coffee</b>. Next time you can "
        "write it in one go: <b>coffee 25rb</b>"
    )


async def test_the_name_brings_back_the_usual_draft(talk: Conversation) -> None:
    await talk.person.say("25rb")
    await talk.person.say("kopi")
    assert last_buttons(talk.session)[0].startswith("save:")
    assert "kopi" in talk.seen()[-1]


async def test_batal_ends_the_wait_and_keeps_nothing(talk: Conversation) -> None:
    await talk.person.say("25rb")
    await talk.person.say("batal")
    assert talk.seen()[-1] == EN.name_wait_cancelled
    assert await talk.count(entry_drafts) == 0


async def test_the_help_word_typed_alone_shows_help(talk: Conversation) -> None:
    await talk.person.say("bantuan")
    help_text = layout.help_message(EN).as_kwargs()["text"]
    assert talk.seen()[-1] == help_text
