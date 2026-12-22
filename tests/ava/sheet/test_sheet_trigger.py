"""Migration 0038's `mark_sheet_due`, against the real database: a change to what the tabs
show makes a connected sheet due 30 seconds later, edits in a row become one write, and no
change waits more than 2 minutes (design, section 3)."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import RowMapping, select, update

from ava.content.sheet_tables import sheet_updates
from ava.content.tables import users
from ava.database.owner_scope import scope_to
from ava.metadata.records import Owner
from ava.metadata.vocabulary import OwnerKind

from ...conftest import Databases
from ...support.sheet_fakes import FakeSheets
from ...support.sheet_people import add_savings, connect_person

DEBOUNCE = timedelta(seconds=30)
LONGEST_WAIT = timedelta(minutes=2)


async def _save(databases: Databases, user_id: uuid.UUID) -> None:
    """A holding saved the way the app saves one: Yosan's login, scoped to the person."""
    async with databases.app.begin() as connection:
        await scope_to(connection, Owner(kind=OwnerKind.USER, owner_id=user_id), user_id)
        await add_savings(connection, user_id, "tabungan", 1_000)


async def _queued(databases: Databases, user_id: uuid.UUID) -> RowMapping | None:
    async with databases.owner.connect() as connection:
        found = await connection.execute(
            select(sheet_updates).where(sheet_updates.c.user_id == user_id)
        )
        return found.mappings().first()


async def _queued_now(databases: Databases, user_id: uuid.UUID) -> RowMapping:
    queued = await _queued(databases, user_id)
    assert queued is not None
    return queued


async def test_a_holding_change_makes_the_sheet_due_30_seconds_later(
    databases: Databases,
) -> None:
    person = await connect_person(databases.owner, FakeSheets())
    await _save(databases, person.user_id)
    queued = await _queued_now(databases, person.user_id)
    assert queued["due_at"] - queued["first_change_at"] == DEBOUNCE
    assert queued["tries"] == 0


async def test_a_further_change_pushes_the_sheet_back(databases: Databases) -> None:
    person = await connect_person(databases.owner, FakeSheets())
    await _save(databases, person.user_id)
    first = await _queued_now(databases, person.user_id)
    await _save(databases, person.user_id)
    second = await _queued_now(databases, person.user_id)
    assert second["due_at"] > first["due_at"]
    assert second["first_change_at"] == first["first_change_at"]


async def test_changes_never_wait_past_2_minutes_after_the_first(databases: Databases) -> None:
    person = await connect_person(databases.owner, FakeSheets())
    await _save(databases, person.user_id)
    long_ago = datetime.now(UTC) - timedelta(seconds=100)
    async with databases.owner.begin() as connection:
        await connection.execute(update(sheet_updates).values(first_change_at=long_ago))
    await _save(databases, person.user_id)
    assert (await _queued_now(databases, person.user_id))["due_at"] == long_ago + LONGEST_WAIT


async def test_a_person_without_a_connected_sheet_gets_no_row(databases: Databases) -> None:
    user_id = uuid.uuid4()
    async with databases.owner.begin() as connection:
        await connection.execute(
            users.insert().values(user_id=user_id, created_at=datetime.now(UTC))
        )
    await _save(databases, user_id)
    assert await _queued(databases, user_id) is None


@pytest.mark.parametrize(
    ("column", "value"), [("home_currency", "JPY"), ("time_zone", "Asia/Tokyo")]
)
async def test_a_new_home_currency_or_time_zone_makes_the_sheet_due(
    databases: Databases, column: str, value: str
) -> None:
    person = await connect_person(databases.owner, FakeSheets())
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users).where(users.c.user_id == person.user_id).values({column: value})
        )
    assert await _queued(databases, person.user_id) is not None


async def test_a_sheet_waiting_out_a_retry_keeps_its_time(databases: Databases) -> None:
    person = await connect_person(databases.owner, FakeSheets())
    await _save(databases, person.user_id)
    retry_at = datetime.now(UTC) + timedelta(minutes=15)
    async with databases.owner.begin() as connection:
        await connection.execute(update(sheet_updates).values(tries=3, due_at=retry_at))
    await _save(databases, person.user_id)
    assert (await _queued_now(databases, person.user_id))["due_at"] == retry_at
