"""A code sent from a chat no account owns, held by Ava until "ya" (bug hunt 112).

A message in between closes the connect question, but Ava still holds the claim: the guide
then asks for "ya", and "setuju" finishes the connect as "ya" does, so a person who has an
account never opens a second one.
"""

from sqlalchemy import func, select

from ava.content.tables import users
from ava.whatsapp.connect import CONNECT_CODE_LIFETIME
from whatsapp.chat_state import ChatState
from whatsapp.lines import ID as OWN_ID
from whatsapp.newcomer_lines import ID as NEWCOMER_ID

from ..conftest import Databases
from ..support.whatsapp_fixtures import new_lid
from ..support.whatsapp_people import ready_person, whatsapp_id_of
from ..support.whatsapp_talk import talk

CLAIM_WAITING = NEWCOMER_ID.claim_waiting.format(yes="ya")


async def _people(databases: Databases) -> int:
    async with databases.owner.connect() as connection:
        return int(await connection.scalar(select(func.count()).select_from(users)) or 0)


async def test_setuju_after_a_held_code_connects_the_account_and_opens_no_second_one(
    databases: Databases,
) -> None:
    owner, lid = await ready_person(databases.app), new_lid()
    async with talk(databases.app) as chat:
        await chat.say(lid, f"HUBUNGKAN {await chat.new_code(owner)}")
        await chat.say(lid, "halo")
        before = await _people(databases)
        heard = await chat.say(lid, "setuju")
    assert heard == [OWN_ID.connected]
    assert await _people(databases) == before
    assert await whatsapp_id_of(databases.app, owner) == lid


async def test_after_a_restart_setuju_to_the_guide_still_finishes_a_held_code(
    databases: Databases,
) -> None:
    """The restarted service forgot the code and shows the guide, but Ava still holds the
    claim, so the "setuju" the guide asks for connects rather than signs up."""
    owner, lid = await ready_person(databases.app), new_lid()
    async with talk(databases.app) as chat:
        await chat.say(lid, f"HUBUNGKAN {await chat.new_code(owner)}")
    async with talk(databases.app) as restarted:
        await restarted.say(lid, "halo")
        before = await _people(databases)
        heard = await restarted.say(lid, "setuju")
    assert heard == [OWN_ID.connected]
    assert await _people(databases) == before


async def test_while_a_code_is_held_a_message_is_told_ya_finishes_connecting(
    databases: Databases,
) -> None:
    owner, lid = await ready_person(databases.app), new_lid()
    async with talk(databases.app) as chat:
        await chat.say(lid, f"HUBUNGKAN {await chat.new_code(owner)}")
        heard = await chat.say(lid, "halo")
    assert heard == [CLAIM_WAITING]


async def test_an_entry_while_a_code_is_held_is_told_it_was_not_saved_and_to_reply_ya(
    databases: Databases,
) -> None:
    owner, lid = await ready_person(databases.app), new_lid()
    async with talk(databases.app) as chat:
        await chat.say(lid, f"HUBUNGKAN {await chat.new_code(owner)}")
        heard = await chat.say(lid, "kopi 35rb")
    assert heard == [f"{NEWCOMER_ID.not_saved}\n{CLAIM_WAITING}"]


def test_a_held_code_is_forgotten_once_it_runs_out() -> None:
    now = [0.0]
    state = ChatState(clock=lambda: now[0])
    state.hold_claim("chat")
    now[0] = CONNECT_CODE_LIFETIME.total_seconds()
    assert not state.is_claim_held("chat")
