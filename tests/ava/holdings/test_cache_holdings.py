"""The answer cache and holdings (slice A4, migrations 0035 and 0036): a changed holding or
own kind, the assets switch and a new price fetch each give the same question a new key,
so an answer about worth is never replayed after what it was worked out from has changed."""

import uuid
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import update

from ava.ask.answer_cache import AskedIn, CacheKey, cache_key
from ava.content.asset_tables import custom_holding_kinds, loan_payments
from ava.metadata.records import Owner
from ava.metadata.vocabulary import OwnerKind

from ...conftest import Databases
from ...support.ava_client import add_person
from ...support.holding_fixtures import (
    NOW,
    add_gold,
    add_loan,
    add_price,
    add_stocks,
    pay_loan,
    switch_assets,
)

TODAY = date(2026, 12, 14)
QUESTION = "What is my net worth?"


async def _key(databases: Databases, user_id: uuid.UUID) -> CacheKey:
    owner = Owner(kind=OwnerKind.USER, owner_id=user_id)
    async with databases.owner.connect() as connection:
        return await cache_key(connection, owner, AskedIn("personal", "en"), TODAY, QUESTION)


async def _person_with_assets_on(databases: Databases) -> uuid.UUID:
    user_id = await add_person(databases.app)
    async with databases.owner.begin() as connection:
        await switch_assets(connection, user_id, is_on=True)
    return user_id


async def test_a_new_holding_gives_the_question_a_new_key(databases: Databases) -> None:
    user_id = await _person_with_assets_on(databases)
    before = await _key(databases, user_id)
    async with databases.owner.begin() as connection:
        await add_gold(connection, user_id, 5_000)
    assert await _key(databases, user_id) != before


async def test_a_changed_loan_payment_gives_the_question_a_new_key(databases: Databases) -> None:
    user_id = await _person_with_assets_on(databases)
    async with databases.owner.begin() as connection:
        loan = await add_loan(connection, user_id, 15_000_000)
        await pay_loan(connection, user_id, loan, 1_200_000, TODAY)
    before = await _key(databases, user_id)
    async with databases.owner.begin() as connection:  # only the payment, not its entry
        await connection.execute(update(loan_payments).values(amount_minor=1_000_000))
    assert await _key(databases, user_id) != before


async def test_switching_assets_off_gives_the_question_a_new_key(databases: Databases) -> None:
    user_id = await _person_with_assets_on(databases)
    before = await _key(databases, user_id)
    async with databases.owner.begin() as connection:
        await switch_assets(connection, user_id, is_on=False, at=NOW + timedelta(hours=1))
    assert await _key(databases, user_id) != before


async def test_a_new_price_fetch_gives_the_question_a_new_key(databases: Databases) -> None:
    user_id = await _person_with_assets_on(databases)
    before = await _key(databases, user_id)
    async with databases.owner.begin() as connection:
        await add_price(connection, "XAU", "IDR", Decimal(1_500_000), at=NOW + timedelta(days=1))
    assert await _key(databases, user_id) != before


async def test_someone_elses_holding_leaves_the_key_alone(databases: Databases) -> None:
    user_id = await _person_with_assets_on(databases)
    other = await _person_with_assets_on(databases)
    before = await _key(databases, user_id)
    async with databases.owner.begin() as connection:
        await add_gold(connection, other, 5_000)
    assert await _key(databases, user_id) == before


async def test_renaming_a_persons_own_kind_gives_the_question_a_new_key(
    databases: Databases,
) -> None:
    user_id = await _person_with_assets_on(databases)
    async with databases.owner.begin() as connection:
        kind_id = await add_stocks(connection, user_id, 1_000_000)
    before = await _key(databases, user_id)
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(custom_holding_kinds)
            .where(custom_holding_kinds.c.kind_id == kind_id)
            .values(name="Saham Bei")
        )
    assert await _key(databases, user_id) != before
