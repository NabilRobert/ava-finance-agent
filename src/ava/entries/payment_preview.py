"""What a loan would become if a saved payment were changed or deleted (D162), shown before the
person confirms.

The change is really made, by the same code that saves it, inside a savepoint that is always
undone. So the preview can't disagree with the save, and no rule is written twice.
"""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.api.ledger_models import LoanEffectResponse
from ava.content.asset_tables import loan_payments
from ava.entries.changes import (
    EntryChanges,
    EntryProblemError,
    change_entry,
    delete_entry,
    saved_entry,
)
from ava.holdings.worth import Holding, newest_amount
from ava.holdings.worth_store import is_switched_on, load_holdings
from ava.metadata.records import Owner
from ava.metadata.vocabulary import Feature


async def preview_loan(
    connection: AsyncConnection, owner: Owner, entry_id: uuid.UUID, changes: EntryChanges | None
) -> LoanEffectResponse | None:
    """The entry's loan now and after `changes` (None: the entry is deleted). None when there is
    no loan to show: the entry never paid one, or assets are off."""
    if await saved_entry(connection, owner, entry_id) is None:
        raise EntryProblemError("entry_not_found")
    payment = (
        await connection.execute(
            select(loan_payments.c.holding_id, loan_payments.c.user_id).where(
                loan_payments.c.entry_id == entry_id
            )
        )
    ).first()
    if payment is None or not await is_switched_on(connection, payment.user_id, Feature.ASSETS):
        return None
    [loan] = await load_holdings(connection, payment.user_id, only=payment.holding_id)
    trial = await connection.begin_nested()
    try:
        if changes is None:
            await delete_entry(connection, owner, entry_id)
        else:
            await change_entry(connection, owner, entry_id, changes)
        [changed] = await load_holdings(connection, payment.user_id, only=payment.holding_id)
    finally:
        await trial.rollback()
    return _effect(loan, changed)


def _effect(loan: Holding, changed: Holding) -> LoanEffectResponse:
    return LoanEffectResponse(
        holding_id=loan.holding_id,
        name=loan.name,
        currency=loan.unit,
        before_minor=newest_amount(loan) or 0,
        after_minor=newest_amount(changed) or 0,
        is_closed=loan.closed_on is not None,
    )
