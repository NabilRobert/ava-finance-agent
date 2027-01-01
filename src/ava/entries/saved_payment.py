"""A saved entry that pays a loan, kept in step when the entry is changed (D162).

Only its row in `loan_payments` changes; what is left of the loan is worked out when read
(holdings/loan_payments.py). An entry changed into something else keeps its row, not counted, so
putting the mistake right brings the payment back. Deleting the entry needs nothing here: its row
goes with it.
"""

import uuid

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.api.ledger_models import EntryResponse
from ava.content.asset_tables import loan_payments
from ava.holdings.loan_match import loans_paid_by
from ava.holdings.worth_store import load_holdings
from ava.metadata.vocabulary import EntryDirection


async def move_with_entry(
    connection: AsyncConnection, before: EntryResponse, after: EntryResponse
) -> None:
    """Gives the entry's payment its new day and amount, and counts it only while the entry
    still pays its loan. Does nothing for an entry that never paid one."""
    its_payment = loan_payments.c.entry_id == after.entry_id
    payment = (await connection.execute(select(loan_payments).where(its_payment))).first()
    if payment is None:
        return
    is_counted = payment.is_counted
    # Checked only when one of them changed: the loan may have been renamed since, which takes
    # no payment away.
    if (after.transaction_name, after.direction) != (before.transaction_name, before.direction):
        is_counted = await _pays(connection, after, payment.user_id, payment.holding_id)
    # An amount the person chose for the loan, other than the spending's, stays.
    followed_the_entry = payment.amount_minor == before.amount_minor
    await connection.execute(
        update(loan_payments)
        .where(its_payment)
        .values(
            on_day=after.occurred_on,
            amount_minor=after.amount_minor if followed_the_entry else payment.amount_minor,
            is_counted=is_counted,
        )
    )


async def _pays(
    connection: AsyncConnection, entry: EntryResponse, user_id: uuid.UUID, loan_id: uuid.UUID
) -> bool:
    """Whether the entry reads as a payment of this loan."""
    if entry.direction != EntryDirection.SPENDING:
        return False
    loans = await load_holdings(connection, user_id, only=loan_id)
    return bool(loans_paid_by(entry.transaction_name, loans))
