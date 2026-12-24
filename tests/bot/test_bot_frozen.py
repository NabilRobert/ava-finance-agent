"""A frozen person in the bot (D102): whatever would record or ask gets the one paused line,
and a card shown before the Freeze can't be saved after it."""

from collections.abc import AsyncGenerator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import update

from ava.content.tables import users
from bot.lines_en import EN

from ..conftest import Databases
from ..support.bot_conversation import Conversation, talk_to_bot
from ..support.fake_telegram import last_buttons


@pytest.fixture
async def talk(databases: Databases, tmp_path: Path) -> AsyncGenerator[Conversation]:
    async with talk_to_bot(databases, tmp_path) as conversation:
        await conversation.person.say("/start")
        await conversation.person.tap(last_buttons(conversation.session)[0])  # "I agree"
        await conversation.set_up()
        yield conversation


async def _freeze(talk: Conversation) -> None:
    async with talk.databases.owner.begin() as connection:
        await connection.execute(
            update(users)
            .where(users.c.user_id == await talk.user_id())
            .values(frozen_at=datetime.now(UTC), frozen_reason="asked")
        )


async def test_a_frozen_person_hears_the_paused_line_for_an_entry(talk: Conversation) -> None:
    await _freeze(talk)
    await talk.person.say("kopi 35rb")
    assert talk.seen()[-1] == EN.frozen


async def test_a_frozen_person_hears_the_paused_line_for_a_question(talk: Conversation) -> None:
    await _freeze(talk)
    await talk.person.say("berapa pengeluaranku bulan ini?")
    assert talk.seen()[-1] == EN.frozen


async def test_a_card_from_before_the_freeze_is_not_saved(talk: Conversation) -> None:
    await talk.person.say("kopi 35rb")
    save = last_buttons(talk.session)[0]
    await _freeze(talk)
    await talk.person.tap(save)
    assert talk.seen()[-1] == EN.frozen
