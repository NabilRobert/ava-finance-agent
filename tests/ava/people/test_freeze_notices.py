"""The pause notice a WhatsApp-only person is owed (D102, D117): one when what they were last
told is no longer true, none when a pause and its end cancel out, none for anyone the web
tells on Telegram."""

import uuid
from datetime import UTC, datetime

from ava.people.approvals import block_person
from ava.people.freeze_notices import FreezeState, mark_freeze_told, owed_freeze_notice
from ava.people.freezing import freeze_person, unfreeze_person

from ...conftest import Databases
from ...support.whatsapp_people import connected_person, ready_person

REASON = "asked by email on 20 December"


async def _freeze(databases: Databases, user_id: uuid.UUID) -> None:
    async with databases.app.begin() as connection:
        await freeze_person(connection, user_id, REASON, datetime.now(UTC))


async def _unfreeze(databases: Databases, user_id: uuid.UUID) -> None:
    async with databases.app.begin() as connection:
        await unfreeze_person(connection, user_id, datetime.now(UTC))


async def _take(databases: Databases, user_id: uuid.UUID) -> FreezeState | None:
    """Read and, as a reply that went, marked told."""
    async with databases.app.begin() as connection:
        owed = await owed_freeze_notice(connection, user_id)
        if owed is not None:
            await mark_freeze_told(connection, user_id, owed, datetime.now(UTC))
        return owed


async def _whatsapp_only(databases: Databases) -> uuid.UUID:
    user_id, _ = await connected_person(databases.app, telegram_user_id=None)
    return user_id


async def test_a_pause_is_owed_once(databases: Databases) -> None:
    person = await _whatsapp_only(databases)
    await _freeze(databases, person)
    assert await _take(databases, person) == "frozen"
    assert await _take(databases, person) is None


async def test_the_end_of_a_pause_they_know_of_is_owed(databases: Databases) -> None:
    person = await _whatsapp_only(databases)
    await _freeze(databases, person)
    await _take(databases, person)
    await _unfreeze(databases, person)
    assert await _take(databases, person) == "unfrozen"


async def test_a_pause_that_ended_unseen_owes_nothing(databases: Databases) -> None:
    person = await _whatsapp_only(databases)
    await _freeze(databases, person)
    await _unfreeze(databases, person)
    assert await _take(databases, person) is None


async def test_paused_again_unseen_owes_one_notice_of_the_pause(databases: Databases) -> None:
    person = await _whatsapp_only(databases)
    await _freeze(databases, person)
    await _unfreeze(databases, person)
    await _freeze(databases, person)
    assert await _take(databases, person) == "frozen"


async def test_pausing_someone_already_paused_leaves_their_notice(databases: Databases) -> None:
    person = await _whatsapp_only(databases)
    await _freeze(databases, person)
    await _freeze(databases, person)  # changes nothing, so it must not cancel the notice
    assert await _take(databases, person) == "frozen"


async def test_someone_with_both_chats_is_owed_nothing(databases: Databases) -> None:
    person, _ = await connected_person(databases.app)
    await _freeze(databases, person)
    assert await _take(databases, person) is None  # the web tells their Telegram


async def test_someone_with_telegram_alone_is_owed_nothing(databases: Databases) -> None:
    person = await ready_person(databases.app)
    await _freeze(databases, person)
    assert await _take(databases, person) is None


async def test_a_block_drops_the_pause_notice_with_the_pause(databases: Databases) -> None:
    person = await _whatsapp_only(databases)
    await _freeze(databases, person)
    async with databases.app.begin() as connection:
        await block_person(connection, person, datetime.now(UTC))
    assert await _take(databases, person) is None


async def test_an_unfreeze_between_reading_and_sending_stays_owed(databases: Databases) -> None:
    """Told "paused" from what was read, while the admin unpaused meanwhile (bug 139)."""
    person = await _whatsapp_only(databases)
    await _freeze(databases, person)
    async with databases.app.begin() as connection:
        read = await owed_freeze_notice(connection, person)
    await _unfreeze(databases, person)
    async with databases.app.begin() as connection:
        assert read is not None
        await mark_freeze_told(connection, person, read, datetime.now(UTC))
    assert await _take(databases, person) == "unfrozen"


async def test_nobody_by_that_id_is_owed_nothing(databases: Databases) -> None:
    assert await _take(databases, uuid.uuid4()) is None
