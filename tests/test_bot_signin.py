"""The sign-in notice's "Not me" on Telegram (src/bot/signin.py): one tap signs the person
out of every web session."""

from collections.abc import AsyncGenerator
from pathlib import Path

import pytest
from sqlalchemy import select

from ava.content.tables import users
from bot.signin_lines import EN
from tests.bot_conversation import Conversation, talk_to_bot
from tests.conftest import Databases


@pytest.fixture
async def talk(databases: Databases, tmp_path: Path) -> AsyncGenerator[Conversation]:
    async with talk_to_bot(databases, tmp_path) as conversation:
        await conversation.agree_and_approve()
        yield conversation


async def _signed_out_at(talk: Conversation) -> object:
    async with talk.databases.owner.connect() as connection:
        return await connection.scalar(
            select(users.c.sessions_valid_after).where(users.c.user_id == await talk.user_id())
        )


async def test_not_me_signs_the_person_out_everywhere(talk: Conversation) -> None:
    assert await _signed_out_at(talk) is None
    await talk.person.tap("notme")
    assert await _signed_out_at(talk) is not None
    assert talk.seen()[-1] == EN.signed_out
