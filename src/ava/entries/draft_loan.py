"""The loan a draft pays (D162): shown on the draft as it is and as it will be, and lowered when
the draft is saved.

The draft remembers the loans its name fits (`entry_drafts.loan_ids`). One is lowered; of several,
the person picks. A loan added while the draft waits, perhaps with this payment already taken
off, is left alone.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import NotRequired, TypedDict

from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.asset_tables import loan_payments
from ava.holdings.loan_match import loans_paid_by
from ava.holdings.loan_payments import left_after
from ava.holdings.worth import Holding, newest_amount
from ava.holdings.worth_store import is_switched_on, load_holdings
from ava.metadata.records import Owner
from ava.metadata.vocabulary import EntryDirection, Feature, HoldingSide, OwnerKind
from ava.parsing.loan_subjects import paid_subject, says_it_pays


@dataclass(frozen=True)
class LoanChoice:
    """The loans a draft's name fits, and what the person chose about them."""

    fitting: Sequence[uuid.UUID] = ()  # found when the draft was made or renamed
    picked: uuid.UUID | None = None  # None: not picked, or there was nothing to pick
    amount_minor: int | None = None  # None: the loan goes down by the whole payment
    is_left_alone: bool = False  # the person said to save only the spending

    @property
    def loan_id(self) -> uuid.UUID | None:
        """The loan that goes down; None when none fits or the person must still pick."""
        if self.picked is None and len(self.fitting) == 1:
            return self.fitting[0]
        return self.picked


@dataclass(frozen=True)
class Payment:
    """An entry's fields that decide whether it pays a loan, which one, and by how much."""

    name: str
    amount_minor: int | None  # None while the person must still choose the amount
    currency: str
    direction: EntryDirection
    occurred_on: date
    loan: LoanChoice

    @property
    def can_lower_a_loan(self) -> bool:
        return (
            not self.loan.is_left_alone
            and self.direction == EntryDirection.SPENDING
            and paid_subject(self.name) is not None
        )

    @property
    def lowers_by(self) -> int | None:
        """How much the loan goes down; None while the amount is still to be chosen."""
        if self.amount_minor is None or self.loan.amount_minor is None:
            return self.amount_minor
        return self.loan.amount_minor


class PaidLoan(TypedDict):
    """The loan a draft pays, as the front ends show it."""

    holding_id: str
    name: str
    before_minor: int  # what is left now, in the draft's currency
    lowered_by_minor: int  # the whole payment, unless the person chose another amount
    after_minor: int  # what is left once the draft is saved
    # The day its amount was typed, when that is after the payment: the loan then stays as typed.
    typed_later_on: str | None  # "2026-12-16"


class OfferedLoan(TypedDict):
    """One of several loans a payment may be for, as the front ends offer it."""

    holding_id: str
    name: str
    left_minor: int  # in the draft's currency


class OtherCurrencyLoan(TypedDict):
    """The loan a payment fits but can't lower, being in another currency."""

    name: str
    currency: str  # the loan's


class LoanOnDraft(TypedDict):
    """What a draft says about the loans it fits: one of these, or nothing."""

    loan: NotRequired[PaidLoan]  # the loan it pays
    loan_choices: NotRequired[list[OfferedLoan]]  # the person must pick one before saving
    loan_in_other_currency: NotRequired[OtherCurrencyLoan]  # only the spending will be saved


class LoweredLoan(TypedDict):
    """The loan a saved entry lowered, as the front ends say it."""

    name: str
    left_minor: int  # in the entry's currency


class LoanOutcome(TypedDict):
    """What saving did to the loan the draft showed; empty when the entry pays none."""

    loan: NotRequired[LoweredLoan]
    # Set only when True: the loan was closed or deleted, or assets switched off, while the
    # draft waited, so only the spending was saved.
    is_loan_left_alone: NotRequired[bool]


async def _open_loans(connection: AsyncConnection, owner: Owner) -> list[Holding]:
    """The loans a payment may be for; none for a business or with assets off."""
    if owner.kind != OwnerKind.USER:
        return []
    if not await is_switched_on(connection, owner.owner_id, Feature.ASSETS):
        return []
    return [
        holding
        for holding in await load_holdings(connection, owner.owner_id)
        if holding.side == HoldingSide.OWED and holding.closed_on is None
    ]


async def find_loans(
    connection: AsyncConnection, owner: Owner, entry_name: str, currency: str
) -> list[str]:
    """The ids of every open loan an entry's name fits, as `entry_drafts.loan_ids` keeps them.
    Ones in another currency only when no other fits: the draft then says why they stay."""
    if paid_subject(entry_name) is None:
        return []
    loans = await _open_loans(connection, owner)
    fitting = loans_paid_by(entry_name, [loan for loan in loans if loan.unit == currency])
    if not fitting:
        fitting = loans_paid_by(entry_name, loans)
    return [str(loan.holding_id) for loan in fitting]


async def find_loans_in(
    connection: AsyncConnection, owner: Owner, message: str, entry_name: str, currency: str
) -> list[str]:
    """The same for an entry read from a message, which must say it was paid: "utang ke budi
    500rb" is a new debt, whatever the entry's name fits."""
    if not says_it_pays(message):
        return []
    return await find_loans(connection, owner, entry_name, currency)


def _as_paid(loan: Holding, payment: Payment, lowers_by: int) -> PaidLoan:
    """The loan as it is and as the draft would leave it."""
    typed_on = loan.amounts[-1][0] if loan.amounts else payment.occurred_on
    return {
        "holding_id": str(loan.holding_id),
        "name": loan.name,
        "before_minor": newest_amount(loan) or 0,
        "lowered_by_minor": lowers_by,
        "after_minor": left_after(loan, payment.occurred_on, lowers_by),
        "typed_later_on": typed_on.isoformat() if typed_on > payment.occurred_on else None,
    }


def _as_offered(loan: Holding) -> OfferedLoan:
    return {
        "holding_id": str(loan.holding_id),
        "name": loan.name,
        "left_minor": newest_amount(loan) or 0,
    }


async def loan_on_draft(connection: AsyncConnection, owner: Owner, payment: Payment) -> LoanOnDraft:
    """What the draft says about its loans as it now reads; nothing while its amount is still to
    be chosen. A loan closed meanwhile isn't offered, and the last one left is still asked about:
    the payment may have been the closed one's last."""
    loan_id, lowers_by = payment.loan.loan_id, payment.lowers_by
    if not payment.loan.fitting or lowers_by is None or not payment.can_lower_a_loan:
        return {}
    still_open = [
        loan
        for loan in await _open_loans(connection, owner)
        if loan.holding_id in payment.loan.fitting
    ]
    payable = loans_paid_by(
        payment.name, [loan for loan in still_open if loan.unit == payment.currency]
    )
    if loan_id is None and payable:
        return {"loan_choices": [_as_offered(loan) for loan in payable]}
    for loan in payable:
        if loan.holding_id == loan_id:
            return {"loan": _as_paid(loan, payment, lowers_by)}
    others = [loan for loan in still_open if loan.unit != payment.currency]
    if len(others) == 1:
        return {"loan_in_other_currency": {"name": others[0].name, "currency": others[0].unit}}
    return {}


async def lower_loan(
    connection: AsyncConnection, owner: Owner, payment: Payment, entry_id: uuid.UUID
) -> LoanOutcome:
    """Keeps the saved entry as a payment of the loan its draft showed, in the entry's own
    transaction, unless the person's last fixes made it something else."""
    if not payment.loan.fitting or not payment.can_lower_a_loan:
        return {}
    open_loans = {loan.holding_id: loan for loan in await _open_loans(connection, owner)}
    still_open = [loan_id for loan_id in payment.loan.fitting if loan_id in open_loans]
    loan_id = payment.loan.loan_id
    if not still_open or (loan_id is not None and loan_id not in open_loans):
        return {"is_loan_left_alone": True}
    loan = open_loans.get(loan_id) if loan_id else None
    if loan is None or loan.unit != payment.currency or not loans_paid_by(payment.name, [loan]):
        return {}
    await connection.execute(
        loan_payments.insert().values(
            entry_id=entry_id,
            holding_id=loan.holding_id,
            user_id=owner.owner_id,
            on_day=payment.occurred_on,
            amount_minor=payment.lowers_by,
            is_amount_chosen=payment.loan.amount_minor is not None,
            created_at=datetime.now(UTC),
        )
    )
    [lowered] = await load_holdings(connection, owner.owner_id, only=loan.holding_id)
    return {"loan": {"name": lowered.name, "left_minor": newest_amount(lowered) or 0}}
