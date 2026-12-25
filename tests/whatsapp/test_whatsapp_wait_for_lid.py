"""A chat WAHA knows no LID for yet links to no account (bug 125, bug hunt 115).

Its "setuju" or code keeps nothing and is told to wait and send again, at most once in 10
minutes, within the strangers' share; the next message after WAHA learns the LID goes
through as usual.
"""

import uuid

from sqlalchemy.ext.asyncio import AsyncEngine

from ava.whatsapp.connect import WhatsAppChat, find_chat_owner
from whatsapp.limits import ChatLimits
from whatsapp.sign_up_lines import ID

from ..conftest import Databases
from ..support.whatsapp_people import ready_person, whatsapp_id_of
from ..support.whatsapp_talk import is_agreement, talk

PHONE = "628990000066"  # a placeholder number, as elsewhere in the tests
NUMBER_ID = f"{PHONE}@c.us"
LID = "666000333@lid"
STRANGERS_SHARE = 10  # ALL_STRANGERS: half of the 20 replies a minute


async def _owner(engine: AsyncEngine, whatsapp_id: str) -> uuid.UUID | None:
    async with engine.begin() as connection:
        return await find_chat_owner(connection, WhatsAppChat(whatsapp_id, PHONE))


async def test_setuju_from_a_chat_with_no_lid_opens_no_account_and_asks_to_wait(
    databases: Databases,
) -> None:
    async with talk(databases.app) as chat:
        assert is_agreement(await chat.say(NUMBER_ID, "halo"))
        answered = await chat.say(NUMBER_ID, "setuju")
        told = chat.newcomers.told
    assert answered == [ID.no_lid_yet]
    assert told == []
    assert await _owner(databases.app, NUMBER_ID) is None


async def test_a_chat_retrying_with_no_lid_hears_the_wait_once_in_ten_minutes(
    databases: Databases,
) -> None:
    async with talk(databases.app) as chat:
        await chat.say(NUMBER_ID, "halo")
        first = await chat.say(NUMBER_ID, "setuju")
        again = await chat.say(NUMBER_ID, "setuju")
    assert first == [ID.no_lid_yet]
    assert again == []


async def test_the_next_message_after_waha_learns_the_lid_signs_up_as_usual(
    databases: Databases,
) -> None:
    async with talk(databases.app) as chat:
        await chat.say(NUMBER_ID, "halo")
        await chat.say(NUMBER_ID, "setuju")
        chat.waha.pairs.append((LID, PHONE))
        assert is_agreement(await chat.say(NUMBER_ID, "halo"))
        await chat.say(NUMBER_ID, "setuju")
        [joined] = chat.newcomers.told
    assert await whatsapp_id_of(databases.app, uuid.UUID(joined)) == LID


async def test_setuju_once_waha_learns_the_lid_accepts_the_agreement_already_shown(
    databases: Databases,
) -> None:
    """The agreement was kept under the chat's number: no second round of the guide."""
    async with talk(databases.app) as chat:
        await chat.say(NUMBER_ID, "halo")
        await chat.say(NUMBER_ID, "setuju")
        chat.waha.pairs.append((LID, PHONE))
        answered = await chat.say(NUMBER_ID, "setuju")
        [joined] = chat.newcomers.told
    assert not is_agreement(answered)
    assert await whatsapp_id_of(databases.app, uuid.UUID(joined)) == LID


async def test_a_code_from_a_chat_with_no_lid_is_kept_for_the_retry(databases: Databases) -> None:
    """Not counted as a wrong code, nor held by the chat: the same code works once WAHA
    names the LID."""
    person = await ready_person(databases.app)
    async with talk(databases.app) as chat:
        code = await chat.new_code(person)
        waiting = await chat.say(NUMBER_ID, f"HUBUNGKAN {code}")
        chat.waha.pairs.append((LID, PHONE))
        await chat.say(NUMBER_ID, f"HUBUNGKAN {code}")
        await chat.say(NUMBER_ID, "ya")
    assert waiting == [ID.no_lid_yet]
    assert await whatsapp_id_of(databases.app, person) == LID


def test_the_wait_takes_a_place_in_the_strangers_share() -> None:
    limits = ChatLimits()
    for _ in range(STRANGERS_SHARE - 1):
        assert limits.may_answer_a_wrong_code()
    assert limits.may_say_wait_for_lid(NUMBER_ID)  # the share's last place
    assert not limits.may_answer_a_wrong_code()


def test_a_full_strangers_share_keeps_the_wait_for_later() -> None:
    """Silence while the share is full, and the chat's one notice isn't used up by it."""
    limits = ChatLimits()
    for _ in range(STRANGERS_SHARE):
        limits.may_answer_a_wrong_code()
    assert not limits.may_say_wait_for_lid(NUMBER_ID)
    limits.strangers.limiter.storage.reset()  # the minute passes
    assert limits.may_say_wait_for_lid(NUMBER_ID)
