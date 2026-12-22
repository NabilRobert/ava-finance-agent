"""Changing a draft's name or amount on Telegram (D20 addendum): the change comes back on
the card to be confirmed, nothing is saved before ✅, and a command typed while the bot
waits for the name or the amount runs as the command."""

from collections.abc import AsyncGenerator
from pathlib import Path

import pytest
from sqlalchemy import select

from ava.content.tables import ledger_entries
from ava.fields import MAX_ENTRY_NAME_CHARS
from bot.lines_en import EN
from tests.conftest import Databases
from tests.support.bot_conversation import Conversation, is_saved_card, talk_to_bot
from tests.support.fake_telegram import last_buttons


@pytest.fixture
async def talk(databases: Databases, tmp_path: Path) -> AsyncGenerator[Conversation]:
    async with talk_to_bot(databases, tmp_path) as conversation:
        await conversation.person.say("/start")
        await conversation.person.tap(last_buttons(conversation.session)[0])  # "I agree"
        await conversation.set_up()
        yield conversation


def _button(talk: Conversation, prefix: str) -> str:
    return next(data for data in last_buttons(talk.session) if data.startswith(prefix))


async def test_a_changed_name_comes_back_to_be_confirmed(talk: Conversation) -> None:
    await talk.person.say("kopi 35rb")
    await talk.person.tap(_button(talk, "name:"))
    assert talk.seen()[-1] == EN.ask_name
    await talk.person.say("Kopi susu gula aren")
    assert "Kopi susu gula aren" in talk.seen()[-1]
    assert await talk.count(ledger_entries) == 0  # nothing before the ✅
    await talk.person.tap(_button(talk, "save:"))
    assert is_saved_card(talk.seen()[-1], "Saved", "Kopi susu gula aren", "Rp35.000")


async def test_a_name_too_long_is_asked_for_again(talk: Conversation) -> None:
    await talk.person.say("kopi 35rb")
    await talk.person.tap(_button(talk, "name:"))
    await talk.person.say("k" * (MAX_ENTRY_NAME_CHARS + 1))
    assert talk.seen()[-1] == EN.name_not_read.format(max_chars=MAX_ENTRY_NAME_CHARS)
    await talk.person.say("kopi susu")
    await talk.person.tap(_button(talk, "save:"))
    async with talk.databases.owner.connect() as connection:
        saved = await connection.scalar(select(ledger_entries.c.transaction_name))
    assert saved == "kopi susu"


async def test_a_command_while_naming_is_not_taken_as_the_name(talk: Conversation) -> None:
    await talk.person.say("kopi 35rb")
    await talk.person.tap(_button(talk, "name:"))
    await talk.person.say("/help")
    assert talk.seen()[-1].startswith(EN.help_intro)  # the help, not a draft named "/help"
    await talk.person.say("kopi susu")
    assert "kopi susu" in talk.seen()[-1]


async def test_a_corrected_amount_comes_back_to_be_confirmed(talk: Conversation) -> None:
    await talk.person.say("kopi 35rb")
    await talk.person.tap(_button(talk, "edit:"))
    assert talk.seen()[-1] == EN.ask_amount
    await talk.person.say("38rb")
    assert "Rp38.000" in talk.seen()[-1]
    assert await talk.count(ledger_entries) == 0  # nothing before the ✅


async def test_a_command_while_correcting_an_amount_runs_as_the_command(talk: Conversation) -> None:
    await talk.person.say("kopi 35rb")
    await talk.person.tap(_button(talk, "edit:"))
    await talk.person.say("/help")
    assert talk.seen()[-1].startswith(EN.help_intro)  # the help, not "that isn't an amount"
    await talk.person.say("38rb")
    assert "Rp38.000" in talk.seen()[-1]
