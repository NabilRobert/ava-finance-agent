"""Approved-only handlers sit behind one check (bot/approval.py). Sign-up is open (D78), so
a newcomer reaches them as soon as they accept; a blocked person gets no reply at all, for
each command, message, photo or draft button, and no second handler answers instead."""

import uuid
from collections.abc import AsyncGenerator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import select

from ava.content.tables import entry_drafts
from ava.people.approvals import block_person
from tests.conftest import Databases
from tests.support.bot_conversation import Conversation, talk_to_bot
from tests.support.fake_telegram import last_buttons

APPROVED_ONLY = ["/help", "/web", "/new", "/summary on", "kopi 35rb", "berapa bulan ini?"]


@pytest.fixture
async def accepted(databases: Databases, tmp_path: Path) -> AsyncGenerator[Conversation]:
    """Someone who has just accepted the agreement, and so is let in."""
    async with talk_to_bot(databases, tmp_path) as talk:
        await talk.person.say("/start")
        await talk.person.tap(last_buttons(talk.session)[0])
        yield talk


@pytest.fixture
async def blocked(accepted: Conversation) -> Conversation:
    async with accepted.databases.app.begin() as connection:
        await block_person(connection, await accepted.user_id(), datetime.now(UTC))
    return accepted


def _replies_after(talk: Conversation, before: int) -> list[str]:
    return talk.seen()[before:]


@pytest.mark.parametrize("text", APPROVED_ONLY)
async def test_a_blocked_person_gets_no_reply_to_any_message(
    blocked: Conversation, text: str
) -> None:
    before = len(blocked.seen())
    await blocked.person.say(text)
    assert _replies_after(blocked, before) == []


async def test_a_blocked_person_s_photo_gets_no_reply(blocked: Conversation) -> None:
    before = len(blocked.seen())
    await blocked.person.send_photo("kopi 35rb")
    assert _replies_after(blocked, before) == []


async def test_a_blocked_person_tapping_a_draft_button_gets_no_reply(
    blocked: Conversation,
) -> None:
    before = len(blocked.seen())
    await blocked.person.tap(f"save:{uuid.uuid4()}")
    assert _replies_after(blocked, before) == []


async def test_an_unknown_command_gets_no_reply_and_no_check(accepted: Conversation) -> None:
    before = len(accepted.seen())
    await accepted.person.say("/nonsense")
    assert _replies_after(accepted, before) == []


async def test_a_newcomer_reaches_the_handler_with_their_user_id_at_once(
    accepted: Conversation,
) -> None:
    await accepted.set_up()
    await accepted.person.say("kopi 35rb")
    async with accepted.databases.owner.connect() as connection:
        owner = await connection.scalar(select(entry_drafts.c.user_id))
    assert owner == await accepted.user_id()
