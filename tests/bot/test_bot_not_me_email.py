"""The email notice's "Not me" on Telegram (bug 138b): the tap removes the email on the
account and its password, ends every web session, and says so."""

from collections.abc import AsyncGenerator
from pathlib import Path

import pytest
from sqlalchemy import exists, select

from ava.content.account_tables import account_emails
from ava.content.tables import users
from bot.signin import NotMeEmail
from bot.signin_lines import EN

from ..conftest import Databases
from ..support.bot_conversation import Conversation, talk_to_bot
from ..support.whatsapp_people import add_email


@pytest.fixture
async def talk(databases: Databases, tmp_path: Path) -> AsyncGenerator[Conversation]:
    async with talk_to_bot(databases, tmp_path) as conversation:
        await conversation.agree_and_set_up()
        yield conversation


async def test_not_me_removes_the_email_and_signs_out_everywhere(talk: Conversation) -> None:
    user_id = await talk.user_id()
    await add_email(talk.databases.app, user_id, "intruder@example.com")
    await talk.person.tap(NotMeEmail().pack())
    has_email = exists().where(account_emails.c.user_id == user_id)
    ended = select(users.c.sessions_valid_after).where(users.c.user_id == user_id)
    async with talk.databases.owner.connect() as connection:
        assert not await connection.scalar(select(has_email))
        assert await connection.scalar(ended) is not None
    assert talk.seen()[-1] == EN.email_undone
