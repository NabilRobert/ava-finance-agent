"""A person's worth read from the database (D54, AS16): only while assets are switched
on, valued with the last stored price on or before the day, and only their own."""

import uuid
from datetime import date, timedelta
from decimal import Decimal

from ava.database.owner_scope import scope_to
from ava.holdings.worth_store import history_for, worth_for
from ava.metadata.records import Owner
from ava.metadata.vocabulary import OwnerKind

from ...conftest import Databases
from ...support.ava_client import add_person
from ...support.holding_fixtures import NOW, add_gold, add_price, switch_assets

DAY = date(2026, 12, 13)


async def _person_with_gold(databases: Databases, milligrams: int, is_on: bool = True) -> uuid.UUID:
    user_id = await add_person(databases.app)
    async with databases.app.begin() as connection:
        await scope_to(connection, Owner(kind=OwnerKind.USER, owner_id=user_id))
        await add_gold(connection, user_id, milligrams)
        await switch_assets(connection, user_id, is_on)
    return user_id


async def _worth(databases: Databases, user_id: uuid.UUID, day: date = DAY) -> int | None:
    async with databases.app.connect() as connection:
        await scope_to(connection, Owner(kind=OwnerKind.USER, owner_id=user_id))
        worth = await worth_for(connection, user_id, "IDR", day)
    return None if worth is None else worth.net


async def test_holdings_are_not_read_while_assets_are_switched_off(databases: Databases) -> None:
    never_on = await _person_with_gold(databases, 1_000, is_on=False)
    switched_off = await _person_with_gold(databases, 1_000)
    async with databases.app.begin() as connection:
        await scope_to(connection, Owner(kind=OwnerKind.USER, owner_id=switched_off))
        await switch_assets(connection, switched_off, is_on=False, at=NOW + timedelta(minutes=1))
    assert (await _worth(databases, never_on), await _worth(databases, switched_off)) == (
        None,
        None,
    )


async def test_the_last_price_on_or_before_the_day_values_the_holding(databases: Databases) -> None:
    user_id = await _person_with_gold(databases, 2_000)  # 2 g
    async with databases.app.begin() as connection:
        await add_price(connection, "XAU", "IDR", Decimal("1500000"), NOW - timedelta(days=2))
        await add_price(connection, "XAU", "IDR", Decimal("1600050.5"), NOW)
    assert await _worth(databases, user_id, DAY - timedelta(days=1)) == 3_000_000  # 2 x 1.5m
    assert await _worth(databases, user_id) == 3_200_101  # 2 x 1,600,050.5


async def test_a_persons_worth_never_counts_someone_elses_holdings(databases: Databases) -> None:
    me = await _person_with_gold(databases, 1_000)
    await _person_with_gold(databases, 9_000_000)
    async with databases.app.begin() as connection:
        await add_price(connection, "XAU", "IDR", Decimal("1000"), NOW)
    assert await _worth(databases, me) == 1_000  # 1 g, not 9 kg more


async def test_the_history_runs_from_the_first_holding_to_today(databases: Databases) -> None:
    user_id = await _person_with_gold(databases, 1_000)
    async with databases.app.begin() as connection:
        await add_price(connection, "XAU", "IDR", Decimal("1000"), NOW - timedelta(days=20))
    async with databases.app.connect() as connection:
        await scope_to(connection, Owner(kind=OwnerKind.USER, owner_id=user_id))
        history = await history_for(connection, user_id, "IDR", DAY)
    assert history is not None
    assert [(point.day, point.net) for point in history] == [(DAY, 1_000)]
