"""The typed words while a bare amount waits for its name (D112, bug hunt 126's brief): none
is ever the name. "ubah" and "ya" say there is no card yet and how to name it, "batal" drops
the amount, and the other words are answered as usual while the amount keeps waiting."""

import pytest
from sqlalchemy import func, select

from ava.content.tables import entry_drafts, ledger_entries
from bot.lines_id import ID as BOT_ID
from whatsapp.lines import ID

from ..conftest import Databases
from ..support.whatsapp_people import connected_person
from ..support.whatsapp_talk import talk

NAME_HINT = ID.name_still_waiting.format(cancel="batal")


async def _count_saved(databases: Databases) -> int:
    async with databases.owner.connect() as connection:
        return await connection.scalar(select(func.count()).select_from(ledger_entries)) or 0


async def _count_drafts(databases: Databases) -> int:
    async with databases.owner.connect() as connection:
        return await connection.scalar(select(func.count()).select_from(entry_drafts)) or 0


@pytest.mark.parametrize("word", ["ubah", "Ubah!", "ya", "simpan"])
async def test_ubah_or_ya_while_a_name_waits_says_how_to_name_it(
    databases: Databases, word: str
) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        await chat.say(lid, "25rb")
        [hint] = await chat.say(lid, word)
        [card] = await chat.say(lid, "kopi")
    assert hint == NAME_HINT
    assert "kopi" in card  # the wait still took the name, never the word


async def test_ya_while_a_name_waits_saves_nothing(databases: Databases) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        await chat.say(lid, "teh 10rb")
        await chat.say(lid, "25rb")
        await chat.say(lid, "ya")
    assert await _count_saved(databases) == 0  # not the older card either


async def test_batal_while_a_name_waits_drops_the_amount_then_ubah_finds_nothing(
    databases: Databases,
) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        await chat.say(lid, "25rb")
        [cancelled] = await chat.say(lid, "batal")
        [nothing] = await chat.say(lid, "ubah")
    assert cancelled == BOT_ID.name_wait_cancelled
    assert nothing == ID.nothing_open
    assert await _count_drafts(databases) == 0


async def test_help_while_a_name_waits_is_answered_and_the_amount_still_waits(
    databases: Databases,
) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        await chat.say(lid, "25rb")
        [help_text] = await chat.say(lid, "bantuan")
        [card] = await chat.say(lid, "kopi")
    assert "*ubah*" in help_text
    assert "kopi" in card


async def test_once_named_ubah_edits_the_card_as_usual(databases: Databases) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        await chat.say(lid, "25rb")
        await chat.say(lid, "kopi")
        [asked] = await chat.say(lid, "ubah")
    assert asked != NAME_HINT and asked != ID.nothing_open


async def test_once_the_named_card_is_saved_ubah_finds_nothing_open(databases: Databases) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        await chat.say(lid, "25rb")
        await chat.say(lid, "kopi")
        await chat.say(lid, "ya")
        [nothing] = await chat.say(lid, "ubah")
    assert nothing == ID.nothing_open


async def test_after_a_restart_ubah_gets_nothing_open_and_the_name_still_counts(
    databases: Databases,
) -> None:
    """The hint lives in the service's memory; Ava's wait outlives a restart."""
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        await chat.say(lid, "25rb")
    async with talk(databases.app) as restarted:
        [nothing] = await restarted.say(lid, "ubah")
        [card] = await restarted.say(lid, "kopi")
    assert nothing == ID.nothing_open
    assert "kopi" in card
