""" "dapet" after something priced, on both chats (bug 243): a data size came with the
purchase, so it stays spending; any other quantity keeps the money in, since "jaga toko 50rb
dapet 5 kg" may be wages in kind. All data made up."""

import uuid
from collections.abc import AsyncGenerator
from pathlib import Path

import pytest
from sqlalchemy import select

from ava.content.tables import entry_drafts

from ..conftest import Databases
from ..support.bot_conversation import talk_to_bot
from ..support.both_chats import BothChats
from ..support.whatsapp_assets import someone_with_assets
from ..support.whatsapp_talk import talk


@pytest.fixture
async def chats(databases: Databases, tmp_path: Path) -> AsyncGenerator[BothChats]:
    """A person on each chat, set up and connected."""
    async with talk_to_bot(databases, tmp_path) as telegram, talk(databases.app) as whatsapp:
        await telegram.agree_and_set_up()
        whatsapp_user, lid = await someone_with_assets(databases, whatsapp, is_on=False)
        yield BothChats(databases, telegram, await telegram.user_id(), whatsapp, whatsapp_user, lid)


async def _drafted_sides(databases: Databases, user_id: uuid.UUID) -> list[tuple[int, str]]:
    columns = entry_drafts.c
    query = select(columns.amount_minor, columns.direction).where(columns.user_id == user_id)
    async with databases.owner.connect() as connection:
        rows = (await connection.execute(query)).all()
    return [(row.amount_minor, str(row.direction)) for row in rows]


@pytest.mark.parametrize(
    ("text", "side"),
    [("pulsa 50rb dapet 10 gb", "spending"), ("jaga toko 50rb dapet 5 kg", "income")],
)
async def test_dapet_after_a_price_drafts_on_the_side_its_quantity_says(
    chats: BothChats, text: str, side: str
) -> None:
    await chats.say(text)
    for user_id in chats.people:
        assert await _drafted_sides(chats.databases, user_id) == [(50_000, side)]
