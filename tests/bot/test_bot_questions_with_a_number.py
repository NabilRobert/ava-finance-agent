"""A question holding a number in Telegram (D156, fix 6): "punya 20jt enaknya diapain" gets
the no-advice line and no draft, as the same words with no number would; an entry beside the
same words is still drafted. Every message is made up."""

from collections.abc import AsyncGenerator
from pathlib import Path

import pytest

from ava.ask.advice import NO_ADVICE_LINES
from ava.content.tables import entry_drafts

from ..conftest import Databases
from ..support.bot_conversation import Conversation, talk_to_bot


@pytest.fixture
async def talk(databases: Databases, tmp_path: Path) -> AsyncGenerator[Conversation]:
    async with talk_to_bot(databases, tmp_path) as conversation:
        await conversation.agree_and_set_up()
        yield conversation


@pytest.mark.parametrize("message", ["punya 20jt enaknya diapain", "bonus 3jt mending buat apa"])
async def test_a_money_choice_with_an_amount_gets_the_no_advice_line_and_no_draft(
    talk: Conversation, message: str
) -> None:
    await talk.person.say(message)

    assert talk.seen()[-1] == NO_ADVICE_LINES["id"]
    assert await talk.count(entry_drafts) == 0


async def test_an_entry_naming_a_thing_and_an_amount_is_still_drafted(talk: Conversation) -> None:
    await talk.person.say("beli saham ANTM 20jt")

    assert await talk.count(entry_drafts) == 1
