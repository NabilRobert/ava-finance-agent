"""A frozen person in the bot (D102): whatever would record or ask gets the one paused line,
and a card shown before the Freeze can't be saved after it."""

from collections.abc import AsyncGenerator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from aiogram.methods import AnswerCallbackQuery
from sqlalchemy import update

from ava.content.tables import users
from bot.lines_en import EN

from ..conftest import Databases
from ..support.bot_conversation import Conversation, talk_to_bot
from ..support.bot_sheet_talk import button, sheet_talk
from ..support.fake_telegram import last_buttons
from ..support.sheet_fakes import FakeSheets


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


async def test_a_frozen_person_hears_the_paused_line_for_new(talk: Conversation) -> None:
    await _freeze(talk)
    await talk.person.say("/new")
    assert talk.seen()[-1] == EN.frozen


async def test_a_new_category_s_name_after_the_freeze_hears_the_paused_line(
    talk: Conversation,
) -> None:
    await talk.person.say("kopi 35rb")
    await talk.person.tap(button(talk, "cats:"))
    await talk.person.tap(button(talk, "ncat:"))
    await _freeze(talk)
    await talk.person.say("ngopi")
    assert talk.seen()[-1] == EN.frozen


async def test_a_thumb_after_the_freeze_hears_the_paused_line(talk: Conversation) -> None:
    await talk.person.say("berapa pengeluaran bulan ini?")
    down = last_buttons(talk.session)[1]
    await _freeze(talk)
    await talk.person.tap(down)
    toasts = [sent for sent in talk.session.sent if isinstance(sent, AnswerCallbackQuery)]
    assert toasts[-1].text == EN.frozen


async def test_agreeing_to_the_sheet_notice_after_the_freeze_hears_the_paused_line(
    databases: Databases, tmp_path: Path
) -> None:
    async with sheet_talk(databases, tmp_path, FakeSheets()) as talk:
        await talk.person.say("/aset")
        await talk.person.tap(button(talk, "aon:1:"))
        await talk.person.say("/sheet")
        agree = button(talk, "shon:1:")
        await _freeze(talk)
        await talk.person.tap(agree)
        assert talk.seen()[-1] == EN.frozen  # not the notice again, to be refused again
