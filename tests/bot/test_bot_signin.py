"""The sign-in notice's "Not me" on Telegram (src/bot/signin.py): one tap signs the person
out of every web session; on a password notice it also removes the password (D92)."""

from collections.abc import AsyncGenerator
from pathlib import Path

import pytest
from sqlalchemy import select

from ava.content.account_tables import account_emails
from ava.content.tables import users
from bot.signin_lines import EN
from tests.conftest import Databases
from tests.support.bot_conversation import Conversation, talk_to_bot
from tests.support.whatsapp_people import add_email


@pytest.fixture
async def talk(databases: Databases, tmp_path: Path) -> AsyncGenerator[Conversation]:
    async with talk_to_bot(databases, tmp_path) as conversation:
        await conversation.agree_and_set_up()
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


async def test_not_me_on_a_password_notice_also_removes_the_password(talk: Conversation) -> None:
    user_id = await talk.user_id()
    await add_email(talk.databases.app, user_id, "rina@example.com")
    async with talk.databases.owner.begin() as connection:
        await connection.execute(
            account_emails.update()
            .where(account_emails.c.user_id == user_id)
            .values(password_hash="$argon2id$a-kept-hash")  # noqa: S106 (a stand-in hash)
        )
    await talk.person.tap("notmepw")
    async with talk.databases.owner.connect() as connection:
        kept_hash = await connection.scalar(
            select(account_emails.c.password_hash).where(account_emails.c.user_id == user_id)
        )
    assert kept_hash is None
    assert await _signed_out_at(talk) is not None
    assert talk.seen()[-1] == EN.reset_undone
