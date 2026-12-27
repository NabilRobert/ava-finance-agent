"""The WhatsApp notice's "Not me" on Telegram (bug 138d): the tap disconnects the WhatsApp
the notice was about and ends every web session; one connected since stays."""

from collections.abc import AsyncGenerator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import select

from ava.content.tables import users
from ava.content.whatsapp_tables import whatsapp_accounts
from ava.whatsapp.owner_telegram import connection_mark
from bot.signin import NotMeWhatsApp
from bot.signin_lines import EN

from ..conftest import Databases
from ..support.bot_conversation import Conversation, talk_to_bot
from ..support.whatsapp_fixtures import new_lid
from ..support.whatsapp_people import whatsapp_id_of

CONNECTED_AT = datetime(2026, 12, 27, 9, 30, 15, 123456, tzinfo=UTC)


@pytest.fixture
async def talk(databases: Databases, tmp_path: Path) -> AsyncGenerator[Conversation]:
    async with talk_to_bot(databases, tmp_path) as conversation:
        await conversation.agree_and_set_up()
        yield conversation


async def _connected_at(talk: Conversation, when: datetime) -> str:
    """A WhatsApp joined at `when`, as a "YA" would connect it."""
    lid = new_lid()
    async with talk.databases.app.begin() as connection:
        await connection.execute(
            whatsapp_accounts.insert().values(
                user_id=await talk.user_id(), whatsapp_id=lid, connected_at=when
            )
        )
    return lid


async def _sessions_ended(talk: Conversation) -> bool:
    query = select(users.c.sessions_valid_after).where(users.c.user_id == await talk.user_id())
    async with talk.databases.owner.connect() as connection:
        return await connection.scalar(query) is not None


async def test_not_me_disconnects_the_whatsapp_the_notice_was_about(talk: Conversation) -> None:
    await _connected_at(talk, CONNECTED_AT)
    await talk.person.tap(NotMeWhatsApp(connection_mark=connection_mark(CONNECTED_AT)).pack())
    assert await whatsapp_id_of(talk.databases.app, await talk.user_id()) is None
    assert await _sessions_ended(talk)
    assert talk.seen()[-1] == EN.whatsapp_undone


async def test_an_old_not_me_leaves_the_whatsapp_connected_since(talk: Conversation) -> None:
    rightful = await _connected_at(talk, CONNECTED_AT)
    older = connection_mark(CONNECTED_AT) - 1
    await talk.person.tap(NotMeWhatsApp(connection_mark=older).pack())
    assert await whatsapp_id_of(talk.databases.app, await talk.user_id()) == rightful
    assert await _sessions_ended(talk)
    assert talk.seen()[-1] == EN.whatsapp_already_gone
