"""On WhatsApp, a bare amount asks what it was for (D112), with the line Telegram sends;
the name brings back the usual draft, and "batal" ends the wait, not an older draft."""

from sqlalchemy import func, select

from ava.content.tables import entry_drafts
from bot.lines_id import ID as BOT_ID
from whatsapp.lines import ID

from ..conftest import Databases
from ..support.whatsapp_people import connected_person
from ..support.whatsapp_talk import talk


async def _drafts_kept(databases: Databases) -> int:
    async with databases.owner.connect() as connection:
        return await connection.scalar(select(func.count()).select_from(entry_drafts)) or 0


async def test_a_bare_amount_asks_its_name_in_whatsapp_bold(databases: Databases) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        [asked] = await chat.say(lid, "Rp 50rb")
    assert asked == (
        "Rp 50rb untuk apa? Balas namanya, misalnya *kopi*. Lain kali bisa langsung: *kopi Rp 50rb*"
    )


async def test_the_name_brings_back_the_usual_draft_to_save(databases: Databases) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        await chat.say(lid, "25rb")
        [card] = await chat.say(lid, "kopi")
        await chat.say(lid, "ya")
    assert "kopi" in card and "*ya*" in card
    assert await _drafts_kept(databases) == 0  # saved


async def test_batal_ends_the_wait_and_leaves_the_older_draft_alone(
    databases: Databases,
) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        await chat.say(lid, "teh 10rb")
        await chat.say(lid, "25rb")
        [cancelled] = await chat.say(lid, "batal")
        [nothing_open] = await chat.say(lid, "ya")
    assert cancelled == BOT_ID.name_wait_cancelled
    assert nothing_open == ID.nothing_open  # "ya" can't save the older draft
    assert await _drafts_kept(databases) == 1  # the older draft, forgotten by the chat
