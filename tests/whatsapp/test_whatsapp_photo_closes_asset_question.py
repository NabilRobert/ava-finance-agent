"""A photo closes an open asset question, like any other message (bug 151;
whatsapp/assets.py: reply_about_assets).

The photo gets its own card, and the next "ya" is about that card: never the assets notice,
the switch-off steps or a holding's change the person moved on from. A voice note or a
sticker is not read at all (waha.py), so it leaves the question open. All data made up.
"""

import uuid

import pytest
from sqlalchemy import func, select

from ava.content.asset_tables import feature_choices, holding_deletions
from ava.content.tables import ledger_entries
from ava.metadata.vocabulary import Feature
from bot.asset_lines import EN

from ..conftest import Databases
from ..support.whatsapp_assets import add_two_golds, saved_holdings, someone_with_assets
from ..support.whatsapp_fixtures import photo_event
from ..support.whatsapp_talk import talk


async def _saved_entries(databases: Databases, user_id: uuid.UUID) -> int:
    query = select(func.count()).where(ledger_entries.c.user_id == user_id)
    async with databases.owner.connect() as connection:
        return await connection.scalar(query) or 0


async def _assets_choices(databases: Databases, user_id: uuid.UUID) -> list[bool]:
    columns = feature_choices.c
    query = select(columns.is_on).where(
        columns.user_id == user_id, columns.feature == Feature.ASSETS
    )
    async with databases.owner.connect() as connection:
        return [row.is_on for row in (await connection.execute(query)).all()]


async def _is_deletion_waiting(databases: Databases, user_id: uuid.UUID) -> bool:
    query = select(holding_deletions.c.user_id).where(holding_deletions.c.user_id == user_id)
    async with databases.owner.connect() as connection:
        return await connection.scalar(query) is not None


async def test_ya_after_a_photo_saves_its_entry_not_the_assets_notice(
    databases: Databases,
) -> None:
    async with talk(databases.app, is_assets_open=True) as chat:
        user_id, lid = await someone_with_assets(databases, chat, is_on=False)
        await chat.say(lid, "aset")
        [card] = await chat.send(photo_event(lid, "kopi 35rb"))
        saved = "\n".join(await chat.say(lid, "ya"))
    assert "kopi" in card.lower() and "kopi" in saved.lower()
    assert await _saved_entries(databases, user_id) == 1
    assert await _assets_choices(databases, user_id) == []  # still off: never agreed to


async def test_ya_after_a_photo_saves_its_entry_not_a_step_of_switching_off(
    databases: Databases,
) -> None:
    async with talk(databases.app, is_assets_open=True) as chat:
        user_id, lid = await someone_with_assets(databases, chat)
        await add_two_golds(databases, user_id)
        await chat.say(lid, "assets off")
        await chat.say(lid, "2")  # delete the holdings: next comes "are you sure?"
        await chat.send(photo_event(lid, "kopi 35rb"))
        saved = "\n".join(await chat.say(lid, "ya"))
    assert "kopi" in saved.lower()
    assert await _saved_entries(databases, user_id) == 1
    assert await _assets_choices(databases, user_id) == [True]  # as it was
    assert not await _is_deletion_waiting(databases, user_id)


async def test_a_photo_without_a_caption_closes_the_notices_question(
    databases: Databases,
) -> None:
    async with talk(databases.app, is_assets_open=True) as chat:
        user_id, lid = await someone_with_assets(databases, chat, is_on=False)
        await chat.say(lid, "aset")
        await chat.send(photo_event(lid))  # Yosan asks for its amount
        await chat.say(lid, "ya")
    assert await _assets_choices(databases, user_id) == []


@pytest.mark.parametrize("mimetype", ["audio/ogg; codecs=opus", "image/webp"])
async def test_a_voice_note_or_sticker_is_not_read_and_leaves_the_question_open(
    databases: Databases, mimetype: str
) -> None:
    async with talk(databases.app, is_assets_open=True) as chat:
        user_id, lid = await someone_with_assets(databases, chat, is_on=False)
        await chat.say(lid, "aset")
        assert await chat.send(photo_event(lid, mimetype=mimetype)) == []
        assert await chat.say(lid, "ya") == [EN.switched_on]
    assert await _assets_choices(databases, user_id) == [True]


async def test_a_photo_during_a_holdings_change_closes_it_and_ya_saves_the_photo(
    databases: Databases,
) -> None:
    async with talk(databases.app) as chat:
        user_id, lid = await someone_with_assets(databases, chat)
        await chat.say(lid, "rumah 2m")
        await chat.say(lid, "ubah")
        await chat.send(photo_event(lid, "kopi 35rb"))
        saved = "\n".join(await chat.say(lid, "ya"))
        assert await chat.say(lid, "2 rumah di Bandung") != [saved]  # no change is open now
    assert "kopi" in saved.lower()
    assert await _saved_entries(databases, user_id) == 1
    assert await saved_holdings(databases, user_id) == []


async def test_whatsapps_retry_of_the_photo_still_leaves_one_entry_and_assets_off(
    databases: Databases,
) -> None:
    async with talk(databases.app, is_assets_open=True) as chat:
        user_id, lid = await someone_with_assets(databases, chat, is_on=False)
        await chat.say(lid, "aset")
        photo = photo_event(lid, "kopi 35rb")
        await chat.send(photo)
        await chat.send(photo)  # the same message id, sent again
        await chat.say(lid, "ya")
    assert await _saved_entries(databases, user_id) == 1
    assert await _assets_choices(databases, user_id) == []
