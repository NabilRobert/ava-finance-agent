"""Reading the payments that lower a person's loans (D162), for worth_store.py.

Each payment is taken from one typed amount: the last one written down before it, by day and
then by the moment it was saved. So typing a new amount starts the count again, and a payment
dated before the first typed amount lowers nothing.
"""

import bisect
import uuid
from collections.abc import Mapping, Sequence
from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.asset_tables import loan_payments
from ava.holdings.worth import LoanPayment

# When an amount was typed: its day, then the moment it was saved.
type TypedAt = tuple[date, datetime]


async def payments_by_loan(
    connection: AsyncConnection,
    user_id: uuid.UUID,
    typed: Mapping[uuid.UUID, Sequence[TypedAt]],
) -> dict[uuid.UUID, list[LoanPayment]]:
    """The payments of each loan in `typed` (its typed amounts, oldest first), oldest first."""
    found = await connection.execute(
        select(
            loan_payments.c.holding_id,
            loan_payments.c.on_day,
            loan_payments.c.amount_minor,
            loan_payments.c.created_at,
        )
        .where(loan_payments.c.user_id == user_id)
        .order_by(loan_payments.c.on_day, loan_payments.c.created_at)
    )
    payments: dict[uuid.UUID, list[LoanPayment]] = {}
    for holding_id, on_day, amount_minor, created_at in found:
        typed_before = bisect.bisect_right(typed.get(holding_id, ()), (on_day, created_at))
        if typed_before > 0:
            payment = LoanPayment(on_day, amount_minor, typed_position=typed_before - 1)
            payments.setdefault(holding_id, []).append(payment)
    return payments
