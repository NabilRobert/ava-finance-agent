"""A recycled number never reaches the account its last holder connected (bug 125).

The story the bug hunt proved: Rina connected while WAHA didn't know her LID, so her row is
<number>@c.us. Her number goes to someone else, whose WhatsApp has a new LID that WAHA pairs
with the number. That chat used to take her row over, web sign-in link and all. Now a chat
reaches an account only by its own id, and the new holder is a stranger who can connect or
sign up.
"""

import uuid

from sqlalchemy.ext.asyncio import AsyncEngine

from ava.whatsapp.connect import WhatsAppChat, find_chat_owner, is_on_another_account

from ..conftest import Databases
from ..support.whatsapp_fixtures import WEB_URL
from ..support.whatsapp_people import connect_directly, ready_person, whatsapp_id_of
from ..support.whatsapp_talk import is_agreement, talk

PHONE = "628990000077"  # a placeholder number, as elsewhere in the tests
RINAS_NUMBER_ID = f"{PHONE}@c.us"
NEW_HOLDERS_LID = "555000111@lid"


async def _connected_by_number(engine: AsyncEngine) -> uuid.UUID:
    rina = await ready_person(engine)
    await connect_directly(engine, rina, RINAS_NUMBER_ID, phone=PHONE)
    return rina


async def _owner(engine: AsyncEngine, chat: WhatsAppChat) -> uuid.UUID | None:
    async with engine.begin() as connection:
        return await find_chat_owner(connection, chat)


async def test_a_recycled_number_on_a_new_lid_gets_no_account(databases: Databases) -> None:
    rina = await _connected_by_number(databases.app)
    assert await _owner(databases.app, WhatsAppChat(NEW_HOLDERS_LID, PHONE)) is None
    assert await whatsapp_id_of(databases.app, rina) == RINAS_NUMBER_ID  # not moved


async def test_the_new_holders_own_claim_is_not_taken_by_the_old_number_row(
    databases: Databases,
) -> None:
    await _connected_by_number(databases.app)
    new_holder = await ready_person(databases.app, telegram_user_id=4343, username="tamu")
    async with databases.app.begin() as connection:
        chat = WhatsAppChat(NEW_HOLDERS_LID, PHONE)
        assert not await is_on_another_account(connection, chat, new_holder)


async def test_a_recycled_number_on_a_new_lid_gets_the_guide_and_no_web_link(
    databases: Databases,
) -> None:
    """Through the WhatsApp service: the new holder is a stranger, so "bantuan" brings the
    newcomer guide with the agreement, and "web" never a sign-in link to Rina's account."""
    await _connected_by_number(databases.app)
    async with talk(databases.app) as chat:
        chat.waha.pairs.append((NEW_HOLDERS_LID, PHONE))
        helped = await chat.say(NEW_HOLDERS_LID, "bantuan")
        linked = await chat.say(NEW_HOLDERS_LID, "web")
    assert is_agreement(helped)
    assert all(WEB_URL not in text for text in linked)


async def test_signing_up_from_the_new_lid_drops_the_old_number_row(
    databases: Databases,
) -> None:
    """Once the new holder joins, the number reaches only them: Rina's row can't be reached
    as <number>@c.us, nor re-keyed onto their LID later."""
    rina = await _connected_by_number(databases.app)
    async with talk(databases.app) as chat:
        chat.waha.pairs.append((NEW_HOLDERS_LID, PHONE))
        await chat.say(NEW_HOLDERS_LID, "halo")
        await chat.say(NEW_HOLDERS_LID, "setuju")
    assert await whatsapp_id_of(databases.app, rina) is None
    assert await _owner(databases.app, WhatsAppChat(NEW_HOLDERS_LID, PHONE)) not in (None, rina)
