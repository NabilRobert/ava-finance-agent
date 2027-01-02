"""Loan payments in the database (D162, migration 0100): what a loan reads as after one, and what
happens when the entry, the loan or a typed amount goes."""

import uuid
from datetime import date, timedelta

import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError

from ava.content.asset_tables import holdings, loan_payments
from ava.content.tables import ledger_entries
from ava.database.owner_scope import scope_to
from ava.holdings.worth_store import worth_for
from ava.metadata.records import Owner
from ava.metadata.vocabulary import OwnerKind

from ...conftest import Databases
from ...support.ava_client import add_person
from ...support.holding_fixtures import NOW, add_loan, pay_loan, switch_assets, type_amount

TYPED_ON = date(2026, 12, 1)
PAID_ON = date(2027, 1, 1)


async def _person_with_a_loan(databases: Databases) -> tuple[uuid.UUID, uuid.UUID]:
    """Someone with assets on who owes 15,000,000 since TYPED_ON, and the loan."""
    user_id = await add_person(databases.app)
    async with databases.owner.begin() as connection:
        await switch_assets(connection, user_id, is_on=True)
        return user_id, await add_loan(connection, user_id, 15_000_000, TYPED_ON)


async def _owed(databases: Databases, user_id: uuid.UUID, day: date = PAID_ON) -> int:
    async with databases.app.connect() as connection:
        await scope_to(connection, Owner(kind=OwnerKind.USER, owner_id=user_id))
        worth = await worth_for(connection, user_id, "IDR", day)
    assert worth is not None
    return worth.owed


async def test_a_stored_payment_lowers_its_loan_from_its_day(databases: Databases) -> None:
    user_id, loan = await _person_with_a_loan(databases)
    async with databases.owner.begin() as connection:
        await pay_loan(connection, user_id, loan, 1_200_000, PAID_ON)
    assert await _owed(databases, user_id, PAID_ON - timedelta(days=1)) == 15_000_000
    assert await _owed(databases, user_id) == 13_800_000


async def test_a_payment_lowers_only_its_own_loan(databases: Databases) -> None:
    user_id, loan = await _person_with_a_loan(databases)
    async with databases.owner.begin() as connection:
        await add_loan(connection, user_id, 2_000_000, TYPED_ON)
        await pay_loan(connection, user_id, loan, 1_200_000, PAID_ON)
    assert await _owed(databases, user_id) == 15_800_000  # 13,800,000 + 2,000,000


async def test_a_payment_dated_before_the_typed_amount_does_not_lower_it(
    databases: Databases,
) -> None:
    user_id, loan = await _person_with_a_loan(databases)
    async with databases.owner.begin() as connection:
        await pay_loan(connection, user_id, loan, 1_200_000, TYPED_ON - timedelta(days=1))
    assert await _owed(databases, user_id) == 15_000_000


@pytest.mark.parametrize(
    ("typed_after_the_payment", "owed"),
    [(timedelta(hours=-1), 13_000_000), (timedelta(hours=1), 14_000_000)],
)
async def test_on_one_day_only_a_payment_after_the_typed_amount_lowers_it(
    databases: Databases, typed_after_the_payment: timedelta, owed: int
) -> None:
    user_id, loan = await _person_with_a_loan(databases)
    paid_at = NOW + timedelta(days=19)
    async with databases.owner.begin() as connection:
        await pay_loan(connection, user_id, loan, 1_000_000, PAID_ON, paid_at)
        typed_at = paid_at + typed_after_the_payment
        await type_amount(connection, user_id, loan, 14_000_000, PAID_ON, typed_at)
    assert await _owed(databases, user_id) == owed


async def test_deleting_the_entry_puts_the_loan_back_up(databases: Databases) -> None:
    user_id, loan = await _person_with_a_loan(databases)
    async with databases.owner.begin() as connection:
        entry_id = await pay_loan(connection, user_id, loan, 1_200_000, PAID_ON)
        await connection.execute(
            delete(ledger_entries).where(ledger_entries.c.entry_id == entry_id)
        )
    assert await _owed(databases, user_id) == 15_000_000


async def test_deleting_the_loan_keeps_the_spending_entry(databases: Databases) -> None:
    user_id, loan = await _person_with_a_loan(databases)
    async with databases.owner.begin() as connection:
        entry_id = await pay_loan(connection, user_id, loan, 1_200_000, PAID_ON)
        await connection.execute(delete(holdings).where(holdings.c.holding_id == loan))
        payments = await connection.scalar(select(func.count()).select_from(loan_payments))
        kept = await connection.scalar(select(ledger_entries.c.entry_id))
    assert (payments, kept) == (0, entry_id)


async def test_a_payment_of_nothing_is_refused(databases: Databases) -> None:
    user_id, loan = await _person_with_a_loan(databases)
    with pytest.raises(IntegrityError, match="loan_payment_is_positive"):
        async with databases.owner.begin() as connection:
            await pay_loan(connection, user_id, loan, 0, PAID_ON)
