"""Approved-only handlers sit behind one check (bot/approval.py): a person not let in gets
the one reply that says why, for each command, message, photo or draft button, and no
second handler answers too; an unknown command gets no reply at all."""

import uuid
from collections.abc import AsyncGenerator
from pathlib import Path

import pytest
from sqlalchemy import select

from ava.content.tables import entry_drafts
from bot.lines_en import EN
from tests.bot_conversation import Conversation, talk_to_bot
from tests.conftest import Databases
from tests.fake_telegram import last_buttons

APPROVED_ONLY = ["/help", "/web", "/new", "/summary on", "kopi 35rb", "berapa bulan ini?"]


@pytest.fixture
async def pending(databases: Databases, tmp_path: Path) -> AsyncGenerator[Conversation]:
    """Someone who accepted the agreement and is waiting for the admin's approval."""
    async with talk_to_bot(databases, tmp_path) as talk:
        await talk.person.say("/start")
        await talk.person.tap(last_buttons(talk.session)[0])
        yield talk


def _replies_after(talk: Conversation, before: int) -> list[str]:
    return talk.seen()[before:]


@pytest.mark.parametrize("text", APPROVED_ONLY)
async def test_a_pending_person_gets_one_waiting_reply_for_each_message(
    pending: Conversation, text: str
) -> None:
    before = len(pending.seen())
    await pending.person.say(text)
    assert _replies_after(pending, before) == [EN.still_waiting]


async def test_a_pending_person_s_photo_gets_one_waiting_reply(pending: Conversation) -> None:
    before = len(pending.seen())
    await pending.person.send_photo("kopi 35rb")
    assert _replies_after(pending, before) == [EN.still_waiting]


async def test_a_pending_person_tapping_a_draft_button_gets_one_waiting_reply(
    pending: Conversation,
) -> None:
    before = len(pending.seen())
    await pending.person.tap(f"save:{uuid.uuid4()}")
    assert _replies_after(pending, before) == [EN.still_waiting]


async def test_an_unknown_command_gets_no_reply_and_no_check(pending: Conversation) -> None:
    before = len(pending.seen())
    await pending.person.say("/nonsense")
    assert _replies_after(pending, before) == []


async def test_an_approved_person_reaches_the_handler_with_their_user_id(
    pending: Conversation,
) -> None:
    await pending.approve()
    await pending.person.say("kopi 35rb")
    async with pending.databases.owner.connect() as connection:
        owner = await connection.scalar(select(entry_drafts.c.user_id))
    assert owner == await pending.user_id()
