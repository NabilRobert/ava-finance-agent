"""A fixed kind's liquid answer (D103) reaches what shows it, as a custom kind's does: the
person's sheet becomes due (0038) and their Ask answers' version rises (0035), so neither
shows the old Liquid figure. Row security keeps each person to their own answers."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import select

from ava.ask.answer_cache import data_version
from ava.content.asset_tables import kind_liquidity
from ava.content.sheet_tables import sheet_updates
from ava.database.owner_scope import scope_to
from ava.holdings.kind_liquidity import choose_kind_liquidity
from ava.metadata.records import Owner
from ava.metadata.vocabulary import HoldingKind, OwnerKind

from ...conftest import Databases
from ...support.sheet_fakes import FakeSheets
from ...support.sheet_people import connect_person


def _owner(user_id: uuid.UUID) -> Owner:
    return Owner(kind=OwnerKind.USER, owner_id=user_id)


async def _choose(databases: Databases, user_id: uuid.UUID, kind: HoldingKind) -> None:
    """Saved the way the app saves it: Yosan's login, scoped to the person."""
    async with databases.app.begin() as connection:
        await scope_to(connection, _owner(user_id), user_id)
        await choose_kind_liquidity(connection, user_id, kind, False, datetime.now(UTC))


async def test_a_fixed_kinds_answer_makes_the_sheet_due(databases: Databases) -> None:
    person = await connect_person(databases.owner, FakeSheets())
    await _choose(databases, person.user_id, HoldingKind.GOLD)
    async with databases.owner.connect() as connection:
        found = await connection.execute(
            select(sheet_updates.c.user_id).where(sheet_updates.c.user_id == person.user_id)
        )
        assert found.first() is not None


async def test_a_fixed_kinds_answer_raises_the_ask_answers_version(databases: Databases) -> None:
    person = await connect_person(databases.owner, FakeSheets())
    async with databases.owner.connect() as connection:
        before = await data_version(connection, _owner(person.user_id))
    await _choose(databases, person.user_id, HoldingKind.GOLD)
    async with databases.owner.connect() as connection:
        assert await data_version(connection, _owner(person.user_id)) > before


async def test_one_persons_answers_are_hidden_from_another(databases: Databases) -> None:
    mine = await connect_person(databases.owner, FakeSheets())
    theirs = await connect_person(databases.owner, FakeSheets())
    await _choose(databases, mine.user_id, HoldingKind.GOLD)
    async with databases.app.begin() as connection:
        await scope_to(connection, _owner(theirs.user_id), theirs.user_id)
        seen = await connection.execute(select(kind_liquidity.c.user_id))
        assert seen.all() == []
