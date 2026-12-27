"""One message, one answer; one chat, one message at a time (bug hunt 112).

WAHA may deliver one event twice at the same moment: the second copy is dropped, because the
message is marked seen before anything is awaited. Two different messages from one chat are
handled one after the other, under that person's lock, while other chats run beside them.
"""

import asyncio
import uuid

import pytest
from sqlalchemy import Table, func, select

from ava.content.tables import entry_drafts, ledger_entries, users
from whatsapp import conversation
from whatsapp.chat_state import ChatState
from whatsapp.reply import Reply

from ..conftest import Databases
from ..support.whatsapp_fixtures import new_lid, new_message_id, text_event
from ..support.whatsapp_people import connected_person
from ..support.whatsapp_talk import Talk, is_agreement, talk

HANDLING_SECONDS = 0.05  # long enough for a second message to arrive mid-handling


async def _count(databases: Databases, table: Table) -> int:
    async with databases.owner.connect() as connection:
        return int(await connection.scalar(select(func.count()).select_from(table)) or 0)


async def _sent_twice_at_once(chat: Talk, lid: str, text: str) -> list[str]:
    """One event (one message id) posted twice concurrently: every text sent back."""
    event = text_event(lid, text, message_id=new_message_id())
    before = len(chat.waha.texts)
    first, second = await asyncio.gather(chat.post(event), chat.post(event))
    assert (first.status_code, second.status_code) == (200, 200)
    return chat.waha.texts[before:]


async def test_an_entry_delivered_twice_at_once_gets_one_card_and_one_draft(
    databases: Databases,
) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        heard = await _sent_twice_at_once(chat, lid, "kopi 35rb")
    assert len(heard) == 1
    assert await _count(databases, entry_drafts) == 1


async def test_ya_delivered_twice_at_once_saves_once_and_replies_once(
    databases: Databases,
) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        await chat.say(lid, "kopi 35rb")
        heard = await _sent_twice_at_once(chat, lid, "ya")
    assert len(heard) == 1
    assert await _count(databases, ledger_entries) == 1


async def test_setuju_delivered_twice_at_once_signs_up_once_and_replies_once(
    databases: Databases,
) -> None:
    lid = new_lid()
    async with talk(databases.app) as chat:
        await chat.say(lid, "halo")
        heard = await _sent_twice_at_once(chat, lid, "setuju")
    assert len(heard) == 1
    assert len(chat.newcomers.told) == 1


async def test_a_setup_answer_delivered_twice_at_once_is_not_read_as_the_next_answer(
    databases: Databases,
) -> None:
    lid = new_lid()
    async with talk(databases.app) as chat:
        await chat.say(lid, "halo")
        await chat.say(lid, "setuju")
        user_id = chat.newcomers.told[-1]
        heard = await _sent_twice_at_once(chat, lid, "2")  # "2. Bahasa Indonesia"
    async with databases.owner.connect() as connection:
        query = select(users.c.language, users.c.home_currency).where(
            users.c.user_id == uuid.UUID(user_id)
        )
        language, currency = (await connection.execute(query)).one()
    assert len(heard) == 1
    assert (language, currency) == ("id", "IDR")  # the copy didn't pick Yen as the currency


class HandlingWatch:
    """Stands in for conversation.handle: holds each message a moment and records how many
    were being handled at once."""

    def __init__(self) -> None:
        self.running = 0
        self.most_at_once = 0

    async def handle(self, *_: object) -> Reply:
        self.running += 1
        self.most_at_once = max(self.most_at_once, self.running)
        await asyncio.sleep(HANDLING_SECONDS)
        self.running -= 1
        return Reply([])


async def test_two_messages_from_one_chat_are_handled_one_after_the_other(
    databases: Databases, monkeypatch: pytest.MonkeyPatch
) -> None:
    watch, lid = HandlingWatch(), new_lid()
    monkeypatch.setattr(conversation, "handle", watch.handle)
    async with talk(databases.app) as chat:
        await asyncio.gather(chat.say(lid, "ubah"), chat.say(lid, "batal"))
    assert watch.most_at_once == 1


async def test_messages_from_two_chats_are_handled_side_by_side(
    databases: Databases, monkeypatch: pytest.MonkeyPatch
) -> None:
    watch = HandlingWatch()
    monkeypatch.setattr(conversation, "handle", watch.handle)
    async with talk(databases.app) as chat:
        await asyncio.gather(chat.say(new_lid(), "halo"), chat.say(new_lid(), "halo"))
    assert watch.most_at_once == 2


async def test_a_quick_answer_sent_with_setuju_is_read_as_the_setup_answer(
    databases: Databases,
) -> None:
    """The "2" waits for "setuju" to finish, so it finds the setup's question open instead
    of being given the newcomer guide."""
    lid = new_lid()
    async with talk(databases.app) as chat:
        await chat.say(lid, "halo")
        _accepted, answer = await asyncio.gather(chat.say(lid, "setuju"), chat.say(lid, "2"))
    assert not is_agreement(answer)
    assert len(chat.newcomers.told) == 1


async def test_a_persons_lock_is_forgotten_once_no_message_holds_or_waits_for_it() -> None:
    state = ChatState()
    async with state.one_at_a_time("person"):
        assert "person" in state.turns
    assert state.turns == {}


async def test_a_persons_lock_is_kept_while_a_message_waits_for_it() -> None:
    state, waiting_started = ChatState(), asyncio.Event()

    async def wait_for_the_lock() -> None:
        waiting_started.set()
        async with state.one_at_a_time("person"):
            pass

    async with state.one_at_a_time("person"):
        waiter = asyncio.create_task(wait_for_the_lock())
        await waiting_started.wait()
        held_lock = state.turns["person"]
    # Released to the waiter, which hasn't run yet: the lock must still be the one it waits on.
    assert state.turns["person"] is held_lock
    await waiter
    assert state.turns == {}
