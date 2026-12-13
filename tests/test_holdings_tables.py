"""Who sees holdings (AS1, AS17): their owner only, behind row-level security; prices are
public; the pipeline reads only the price-fetch log; a person's holdings go with them."""

import uuid
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from sqlalchemy import delete, func, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from ava.content.asset_tables import feature_choices, holding_amounts, holdings, prices
from ava.content.tables import users
from ava.metadata.records import Owner
from ava.metadata.vocabulary import OwnerKind
from ava.owner_scope import scope_to
from tests.ava_client import add_person
from tests.conftest import Databases

NOW = datetime(2026, 12, 13, tzinfo=UTC)


def _person(user_id: uuid.UUID) -> Owner:
    return Owner(kind=OwnerKind.USER, owner_id=user_id)


async def _add_holding(connection: AsyncConnection, user_id: uuid.UUID) -> uuid.UUID:
    holding_id = uuid.uuid4()
    await connection.execute(
        holdings.insert().values(
            holding_id=holding_id,
            user_id=user_id,
            side="owned",
            kind="gold",
            name="emas",
            unit="XAU",
            added_on=date(2026, 12, 1),
            created_at=NOW,
        )
    )
    await connection.execute(
        holding_amounts.insert().values(
            amount_id=uuid.uuid4(),
            holding_id=holding_id,
            user_id=user_id,
            on_day=date(2026, 12, 1),
            amount_minor=10_000,
            request_id=uuid.uuid4(),
            created_at=NOW,
        )
    )
    await connection.execute(
        feature_choices.insert().values(
            choice_id=uuid.uuid4(),
            user_id=user_id,
            feature="assets",
            is_on=True,
            notice_version=1,
            channel="bot",
            chosen_at=NOW,
        )
    )
    return holding_id


async def _two_people_with_holdings(databases: Databases) -> tuple[uuid.UUID, uuid.UUID]:
    me, someone_else = await add_person(databases.app), await add_person(databases.app)
    for person in (me, someone_else):
        async with databases.app.begin() as connection:
            await scope_to(connection, _person(person))
            await _add_holding(connection, person)
    return me, someone_else


async def _owners_seen(engine: AsyncEngine, scope: Owner | None) -> set[uuid.UUID]:
    async with engine.connect() as connection:
        if scope is not None:
            await scope_to(connection, scope)
        seen: set[uuid.UUID] = set()
        for table in (holdings, holding_amounts, feature_choices):
            seen |= set((await connection.scalars(select(table.c.user_id))).all())
        return seen


async def test_a_person_sees_only_their_own_holdings_amounts_and_choices(
    databases: Databases,
) -> None:
    me, _ = await _two_people_with_holdings(databases)
    assert await _owners_seen(databases.app, _person(me)) == {me}
    assert await _owners_seen(databases.app, None) == set()


async def test_a_business_scope_sees_no_ones_holdings(databases: Databases) -> None:
    business_id = uuid.uuid4()
    member = await add_person(databases.app, business_id=business_id)
    async with databases.app.begin() as connection:
        await scope_to(connection, _person(member))
        await _add_holding(connection, member)
    business = Owner(kind=OwnerKind.BUSINESS, owner_id=business_id)
    assert await _owners_seen(databases.app, business) == set()


async def test_yosan_cannot_write_a_holding_for_another_person(databases: Databases) -> None:
    me, someone_else = await add_person(databases.app), await add_person(databases.app)
    with pytest.raises(DBAPIError, match="row-level security"):
        async with databases.app.begin() as connection:
            await scope_to(connection, _person(me))
            await _add_holding(connection, someone_else)


async def test_deleting_a_person_deletes_their_holdings_and_choices(databases: Databases) -> None:
    me, someone_else = await _two_people_with_holdings(databases)
    async with databases.owner.begin() as connection:
        await connection.execute(delete(users).where(users.c.user_id == me))
    assert await _owners_seen(databases.owner, None) == {someone_else}


async def test_prices_are_public_and_the_pipeline_reads_only_the_fetch_log(
    databases: Databases,
) -> None:
    async with databases.app.begin() as connection:
        await connection.execute(
            prices.insert().values(
                price_id=uuid.uuid4(),
                unit="USD",
                currency="IDR",
                price=Decimal("16250.123456789012"),
                source="frankfurter",
                fetched_at=NOW,
            )
        )
    async with databases.app.connect() as connection:  # no scope: public data
        stored = await connection.scalar(select(prices.c.price))
    async with databases.pipeline.connect() as connection:
        fetches = await connection.scalar(text("SELECT count(*) FROM price_fetches"))
        with pytest.raises(DBAPIError, match="permission denied"):
            await connection.execute(select(func.count()).select_from(holdings))
    assert stored == Decimal("16250.123456789012")  # exact, as stored
    assert fetches == 0
