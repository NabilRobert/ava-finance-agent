"""Reading the payments that lower a person's loans (D162), for worth_store.py.

Each payment is taken from one typed amount: the last one written down before it, by day and
then by the moment it was saved. So typing a new amount starts the count again, and a payment
dated before the first typed amount lowers nothing. Neither does one that isn't counted now,
its entry having been changed into something else (entries/saved_payment.py).
"""

import bisect
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import replace
from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.asset_tables import loan_payments
from ava.holdings.worth import Holding, LoanPayment, newest_amount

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
        .where(loan_payments.c.user_id == user_id, loan_payments.c.is_counted)
        .order_by(loan_payments.c.on_day, loan_payments.c.created_at)
    )
    payments: dict[uuid.UUID, list[LoanPayment]] = {}
    for holding_id, on_day, amount_minor, created_at in found:
        typed_before = bisect.bisect_right(typed.get(holding_id, ()), (on_day, created_at))
        if typed_before > 0:
            payment = LoanPayment(on_day, amount_minor, typed_position=typed_before - 1)
            payments.setdefault(holding_id, []).append(payment)
    return payments


def left_after(loan: Holding, on_day: date, amount_minor: int) -> int:
    """What would be left of the loan after one more payment, made on `on_day` and saved now.
    The same as before when the last amount was typed for a later day."""
    typed_before = sum(1 for typed_on, _amount in loan.amounts if typed_on <= on_day)
    payment = LoanPayment(on_day, amount_minor, typed_position=typed_before - 1)
    return newest_amount(replace(loan, payments=[*loan.payments, payment])) or 0
