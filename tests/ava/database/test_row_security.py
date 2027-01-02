"""Row-level security, the second wall behind Ava's owner filters (D38, rule 3).

Each test queries with no owner filter at all, as a buggy query would, and checks what
the database itself lets Ava's login see or write.
"""

import os
import uuid
from datetime import date

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from ava.content.tables import ledger_entries, owner_keys
from ava.crypto import owner_data_key
from ava.database.owner_scope import scope_to
from ava.metadata.records import Owner
from ava.metadata.vocabulary import OwnerKind

from ...conftest import Databases
from ...support.ava_client import add_person

MASTER_KEY = os.urandom(32)
CONTENT_TABLES = (
    "answer_cache",
    "attachments",
    "category_words",
    "chat_messages",
    "custom_categories",
    "custom_holding_kinds",
    "entry_drafts",
    "entry_fixes",
    "feature_choices",
    "holding_amounts",
    "holding_drafts",
    "holdings",
    "kind_liquidity",
    "ledger_entries",
    "loan_payments",
    "owner_data_versions",
    "owner_keys",
    "sheet_connections",
    "sheet_link_codes",
)
# Left out on purpose: `sheet_updates`, the Google Sheet's queue (migration 0038). It holds
# only times and an error kind, and the queue's loop reads every due row before scoping.


def _person(user_id: uuid.UUID) -> Owner:
    return Owner(kind=OwnerKind.USER, owner_id=user_id)


def _entry(user_id: uuid.UUID) -> dict[str, object]:
    return {
        "entry_id": uuid.uuid4(),
        "user_id": user_id,
        "transaction_name": "kopi",
        "amount_minor": 35_000,
        "currency": "IDR",
        "occurred_on": date(2026, 12, 1),
    }


async def _two_people_with_entries(databases: Databases) -> tuple[uuid.UUID, uuid.UUID]:
    me, someone_else = await add_person(databases.app), await add_person(databases.app)
    async with databases.owner.begin() as connection:
        await connection.execute(ledger_entries.insert(), [_entry(me), _entry(someone_else)])
    return me, someone_else


async def _entry_owners(engine: AsyncEngine, scope: Owner | None) -> list[uuid.UUID]:
    async with engine.connect() as connection:
        if scope is not None:
            await scope_to(connection, scope)
        return list((await connection.scalars(select(ledger_entries.c.user_id))).all())


async def test_an_unfiltered_query_sees_only_the_scoped_owners_rows(databases: Databases) -> None:
    me, _ = await _two_people_with_entries(databases)
    assert await _entry_owners(databases.app, _person(me)) == [me]


async def test_without_a_scope_ava_sees_no_ones_rows(databases: Databases) -> None:
    await _two_people_with_entries(databases)
    assert await _entry_owners(databases.app, None) == []


async def test_the_scope_ends_with_its_transaction(databases: Databases) -> None:
    me, _ = await _two_people_with_entries(databases)
    one_connection = create_async_engine(databases.app.url, pool_size=1, max_overflow=0)
    try:
        assert await _entry_owners(one_connection, _person(me)) == [me]
        # The same connection, reused: its settings now read '' rather than unset.
        assert await _entry_owners(one_connection, None) == []
        async with one_connection.connect() as connection:
            assert (await connection.scalars(select(owner_keys.c.owner_id))).all() == []
    finally:
        await one_connection.dispose()


async def test_ava_cannot_write_a_row_for_another_owner(databases: Databases) -> None:
    me, someone_else = await _two_people_with_entries(databases)
    with pytest.raises(DBAPIError, match="row-level security"):
        async with databases.app.begin() as connection:
            await scope_to(connection, _person(me))
            await connection.execute(ledger_entries.insert().values(**_entry(someone_else)))


async def test_a_member_uses_their_own_key_but_not_another_members(databases: Databases) -> None:
    business_id = uuid.uuid4()
    me = await add_person(databases.app, business_id=business_id)
    other_member = await add_person(databases.app)
    for person in (me, other_member):
        async with databases.app.begin() as connection:
            await scope_to(connection, _person(person))
            await owner_data_key(connection, MASTER_KEY, _person(person))
    business = Owner(kind=OwnerKind.BUSINESS, owner_id=business_id)
    async with databases.app.connect() as connection:
        await scope_to(connection, business, me)
        visible = (await connection.scalars(select(owner_keys.c.owner_id))).all()
    assert list(visible) == [me]


async def test_every_content_table_has_row_security_and_no_login_bypasses_it(
    databases: Databases,
) -> None:
    async with databases.owner.connect() as connection:
        secured = await connection.scalars(
            text("SELECT relname FROM pg_class WHERE relrowsecurity ORDER BY relname")
        )
        bypassing = await connection.scalar(
            select(func.count())
            .select_from(text("pg_roles"))
            .where(text("rolname LIKE 'ava_%' AND rolbypassrls"))
        )
    assert tuple(secured.all()) == CONTENT_TABLES
    assert bypassing == 0
