"""A person waiting to be deleted (the grace period, src/ava/deletion/owners.py): Yosan uses
nothing of theirs at once, so their sheet gets no write (src/ava/sheet/update.py:
_read_target) and the price refresh queues no one of them (src/ava/sheet/queue.py:
queue_refresh). Undoing the deletion makes the sheet due again. After the bug hunt's
repro (bug 34)."""

from datetime import UTC, datetime

from sqlalchemy import select

from ava.content.sheet_tables import sheet_updates
from ava.deletion.owners import cancel_deletion, request_deletion
from ava.metadata.records import Owner
from ava.metadata.vocabulary import OwnerKind
from ava.sheet.due import make_due
from ava.sheet.queue import queue_refresh
from ava.sheet.update import Outcome, update_sheet
from tests.conftest import Databases
from tests.support.sheet_fakes import FakeSheets
from tests.support.sheet_people import (
    Person,
    add_savings,
    connect_person,
    note_render,
    services_for,
)

NOW = datetime(2026, 12, 15, 3, tzinfo=UTC)


async def _person_with_savings(
    databases: Databases, sheets: FakeSheets, *, is_pending: bool
) -> Person:
    person = await connect_person(databases.owner, sheets)
    async with databases.owner.begin() as connection:
        await add_savings(connection, person.user_id, "Tabungan", 5_000_000)
        if is_pending:
            await request_deletion(connection, _owner(person), NOW)
        await make_due(connection, person.user_id, NOW)
    return person


def _owner(person: Person) -> Owner:
    return Owner(kind=OwnerKind.USER, owner_id=person.user_id)


async def _update(databases: Databases, sheets: FakeSheets, person: Person) -> Outcome:
    services = services_for(sheets)
    return await update_sheet(databases.app, services, person.user_id, NOW, note_render)


async def test_a_person_not_being_deleted_gets_the_write(databases: Databases) -> None:
    sheets = FakeSheets()
    person = await _person_with_savings(databases, sheets, is_pending=False)
    assert await _update(databases, sheets, person) == Outcome.WRITTEN


async def test_a_person_waiting_to_be_deleted_gets_no_sheet_write(databases: Databases) -> None:
    sheets = FakeSheets()
    person = await _person_with_savings(databases, sheets, is_pending=True)
    assert await _update(databases, sheets, person) != Outcome.WRITTEN
    assert sheets.sheets[person.sheet_id].batches == []


async def test_the_price_refresh_queues_no_one_waiting_to_be_deleted(databases: Databases) -> None:
    sheets = FakeSheets()
    await _person_with_savings(databases, sheets, is_pending=True)
    await _person_with_savings(databases, sheets, is_pending=False)
    async with databases.app.begin() as connection:
        queued = await queue_refresh(connection, NOW)
    assert queued == 1


async def test_undoing_the_deletion_makes_the_sheet_due_again(databases: Databases) -> None:
    sheets = FakeSheets()
    person = await _person_with_savings(databases, sheets, is_pending=True)
    await _update(databases, sheets, person)  # skipped, and dropped from the queue
    async with databases.owner.begin() as connection:
        await cancel_deletion(connection, _owner(person))
        queued = await connection.scalar(
            select(sheet_updates.c.user_id).where(sheet_updates.c.user_id == person.user_id)
        )
    assert queued == person.user_id
    assert await _update(databases, sheets, person) == Outcome.WRITTEN
