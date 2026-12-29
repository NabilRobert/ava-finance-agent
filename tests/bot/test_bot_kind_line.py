"""The kind line in Telegram (D156): its plain numbered lines as Ava wrote them, never drawn in
the figures box, with no 👍/👎 or quick questions under it; an entry in the same message is
offered as ever, with the line after it when the message speaks of dying
or self-harm. Every message is made up."""

from collections.abc import AsyncGenerator
from pathlib import Path

import pytest

from ava.ask.kind_line import kind_text

from ..conftest import Databases
from ..support.bot_conversation import Conversation, talk_to_bot
from ..support.bot_sheet_talk import last_markup


@pytest.fixture
async def talk(databases: Databases, tmp_path: Path) -> AsyncGenerator[Conversation]:
    async with talk_to_bot(databases, tmp_path) as conversation:
        await conversation.agree_and_set_up()
        yield conversation


async def test_the_kind_line_shows_as_plain_lines_with_no_buttons(talk: Conversation) -> None:
    await talk.person.say("i want to die because of debt")

    assert talk.seen()[-1] == kind_text("about_debt", "en")
    assert last_markup(talk) is None


async def test_an_entry_beside_a_wish_to_die_is_offered_with_the_kind_line_after_it(
    talk: Conversation,
) -> None:
    await talk.person.say("pengen mati aja, makan 20rb")

    assert "20" in talk.seen()[-2]  # the entry's draft card, offered as ever
    assert talk.seen()[-1] == kind_text("plain", "en")
