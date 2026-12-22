"""A person's own lists under two requests at once (D60, D61): the 20-item cap and the
one-name rule hold when two changes overlap, as they do from two open tabs, or the bot and
the web together.

Each test leaves the first change's transaction open until the second waits on its turn
(tests/support/waiting.py: wait_until_blocked), then commits the first. Without taking turns, the
second counts and checks names before the first has committed: both pass at 19, and the
same name reaches the unique index (an error, a 500).
"""

import asyncio
import uuid
from collections.abc import Awaitable, Callable

from sqlalchemy import Table, func, select
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from ava.content.asset_tables import custom_holding_kinds
from ava.content.category_tables import custom_categories
from ava.database.owner_scope import scope_to
from ava.entries.custom_categories import MAX_CUSTOM_CATEGORIES, NewCategory, add_category
from ava.holdings.custom_holding_kinds import (
    MAX_CUSTOM_KINDS,
    KindChanges,
    NewKind,
    add_kind,
    change_kind,
)
from ava.lists.change_problems import ChangeProblemError
from ava.metadata.records import Owner
from ava.metadata.vocabulary import EntryDirection, HoldingSide, OwnerKind

from ...conftest import Databases
from ...support.ava_client import add_person
from ...support.waiting import wait_until_blocked

Change = Callable[[AsyncConnection], Awaitable[object]]


def _owner(user_id: uuid.UUID) -> Owner:
    return Owner(kind=OwnerKind.USER, owner_id=user_id)


async def _in_own_transaction(engine: AsyncEngine, user_id: uuid.UUID, change: Change) -> str:
    """'done', or the reason Yosan refused it."""
    try:
        async with engine.begin() as connection:
            await scope_to(connection, _owner(user_id), user_id)
            await change(connection)
    except ChangeProblemError as refused:
        return refused.reason
    return "done"


async def _overlapping(
    databases: Databases, user_id: uuid.UUID, first: Change, second: Change
) -> str:
    """The first change stays open until the second waits for it, then commits; the second's
    outcome."""
    engine = databases.app
    async with engine.connect() as first_connection:
        await first_connection.begin()
        await scope_to(first_connection, _owner(user_id), user_id)
        await first(first_connection)
        second_change = asyncio.create_task(_in_own_transaction(engine, user_id, second))
        await wait_until_blocked(databases.owner, "the second change to wait its turn")
        await first_connection.commit()
    return await second_change


def _add_kind(user_id: uuid.UUID, name: str) -> Change:
    async def change(connection: AsyncConnection) -> object:
        return await add_kind(connection, user_id, NewKind(name, HoldingSide.OWNED))

    return change


def _add_category(user_id: uuid.UUID, name: str) -> Change:
    async def change(connection: AsyncConnection) -> object:
        new = NewCategory(name, EntryDirection.SPENDING)
        return await add_category(connection, _owner(user_id), new)

    return change


async def _stored(databases: Databases, table: Table) -> int:
    async with databases.owner.connect() as connection:
        return await connection.scalar(select(func.count()).select_from(table)) or 0


async def test_two_kinds_added_at_once_at_nineteen_stop_at_the_cap(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    for number in range(MAX_CUSTOM_KINDS - 1):
        await _in_own_transaction(databases.app, user_id, _add_kind(user_id, f"saham {number}"))
    first, second = _add_kind(user_id, "kripto"), _add_kind(user_id, "reksa dana")
    outcome = await _overlapping(databases, user_id, first, second)
    stored = await _stored(databases, custom_holding_kinds)
    assert (outcome, stored) == ("too_many", MAX_CUSTOM_KINDS)


async def test_two_categories_added_at_once_at_nineteen_stop_at_the_cap(
    databases: Databases,
) -> None:
    user_id = await add_person(databases.app)
    for number in range(MAX_CUSTOM_CATEGORIES - 1):
        await _in_own_transaction(databases.app, user_id, _add_category(user_id, f"kopi {number}"))
    first, second = _add_category(user_id, "teh"), _add_category(user_id, "jus")
    outcome = await _overlapping(databases, user_id, first, second)
    stored = await _stored(databases, custom_categories)
    assert (outcome, stored) == ("too_many", MAX_CUSTOM_CATEGORIES)


async def test_one_kind_name_added_twice_at_once_is_refused_as_taken(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    first, second = _add_kind(user_id, "emas batangan"), _add_kind(user_id, "EMAS BATANGAN")
    assert await _overlapping(databases, user_id, first, second) == "name_taken"


async def test_a_kind_renamed_to_a_name_being_added_is_refused_as_taken(
    databases: Databases,
) -> None:
    user_id = await add_person(databases.app)
    async with databases.app.begin() as connection:
        await scope_to(connection, _owner(user_id), user_id)
        kripto = await add_kind(connection, user_id, NewKind("kripto", HoldingSide.OWNED))

    async def rename(connection: AsyncConnection) -> object:
        changes = KindChanges(name="obligasi")
        return await change_kind(connection, user_id, kripto.kind_id, changes)

    first = _add_kind(user_id, "obligasi")
    assert await _overlapping(databases, user_id, first, rename) == "name_taken"


async def test_one_category_name_added_twice_at_once_is_refused_as_taken(
    databases: Databases,
) -> None:
    user_id = await add_person(databases.app)
    first, second = _add_category(user_id, "teh"), _add_category(user_id, "TEH")
    assert await _overlapping(databases, user_id, first, second) == "name_taken"
