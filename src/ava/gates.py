"""The admission gates every request passes, in order, before Ava does any work (G1-G5).

A failed gate raises RefusedError with its reason code; the caller records
the refusal as metadata. The idempotency key is looked up last (G5), so a
refused request never uses up a key.
"""

import hmac
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.agreement.acceptance import accepted_required_version
from ava.content.tables import (
    businesses,
    idempotency_keys,
    memberships,
    pending_deletions,
    users,
)
from ava.metadata.vocabulary import ApprovalStatus, OwnerKind, RefusalReason
from ava.owner_scope import owner_for, scope_to
from ava.parsing.amount import Currency


class RefusedError(Exception):
    def __init__(self, reason: RefusalReason) -> None:
        super().__init__(reason.value)
        self.reason = reason


@dataclass(frozen=True)
class Transaction:
    """The entry a request records (G2): amounts in whole minor units, never floats."""

    entry_id: uuid.UUID | None
    transaction_name: str | None
    amount_minor: int | None
    currency: str | None


@dataclass(frozen=True)
class Admission:
    caller_key: str | None
    idempotency_key: str | None
    user_id: uuid.UUID
    business_id: uuid.UUID | None
    transaction: Transaction | None = None  # set only for requests that record one


def _check_keys(admission: Admission, expected_caller_key: str) -> None:
    """G1: the caller's secret, compared in constant time, and an idempotency key."""
    caller_key = (admission.caller_key or "").encode()
    if (
        not hmac.compare_digest(caller_key, expected_caller_key.encode())
        or not admission.idempotency_key
    ):
        raise RefusedError(RefusalReason.MISSING_KEY)


def _accepts_currency(currency: str | None, business_id: uuid.UUID | None) -> bool:
    """Rupiah in any ledger; yen only in a person's own, since business ledgers wait (D39)."""
    if currency == Currency.IDR:
        return True
    return currency == Currency.JPY and business_id is None


def _check_transaction(admission: Admission) -> None:
    """G2: a request that records a transaction names it and gives an amount in a currency
    its ledger keeps."""
    transaction = admission.transaction
    if transaction is None:
        return
    has_name = bool(transaction.transaction_name and transaction.transaction_name.strip())
    if (
        transaction.entry_id is None
        or not has_name
        or transaction.amount_minor is None
        or not _accepts_currency(transaction.currency, admission.business_id)
    ):
        raise RefusedError(RefusalReason.MISSING_TRANSACTION_FIELDS)


def _not_pending(kind: OwnerKind, owner_id: object) -> Any:
    """During the deletion grace period Ava uses nothing of the owner's (phase 4, 7)."""
    return ~exists().where(
        pending_deletions.c.owner_kind == kind, pending_deletions.c.owner_id == owner_id
    )


async def check_people(connection: AsyncConnection, admission: Admission) -> None:
    """G3: the user exists, Arthur approved them, and they accepted the agreement (D35).

    G4: a business request comes from a member.

    Reads (listing entries) run only these two gates: they record nothing, so they
    need no idempotency key.
    """
    person = (
        await connection.execute(
            select(
                users.c.approval_status,
                users.c.telegram_user_id,
                accepted_required_version(users.c.user_id).label("has_accepted"),
            ).where(
                users.c.user_id == admission.user_id,
                _not_pending(OwnerKind.USER, admission.user_id),
            )
        )
    ).first()
    status = None if person is None else person.approval_status
    if status == ApprovalStatus.PENDING:
        raise RefusedError(RefusalReason.AWAITING_APPROVAL)  # D23: nothing until Arthur says yes
    if person is None or status != ApprovalStatus.APPROVED:
        raise RefusedError(RefusalReason.UNKNOWN_USER)
    # D35: a Telegram person must have accepted the newest agreement that needs it.
    if person.telegram_user_id is not None and not person.has_accepted:
        raise RefusedError(RefusalReason.AGREEMENT_NEEDED)
    if admission.business_id is not None:
        await _check_membership(connection, admission.user_id, admission.business_id)
    # Past G3 and G4 the owner is known: row-level security shows only their rows (D38).
    owner = owner_for(admission.user_id, admission.business_id)
    await scope_to(connection, owner, admission.user_id)


async def _check_membership(
    connection: AsyncConnection, user_id: uuid.UUID, business_id: uuid.UUID
) -> None:
    """G4. D23: both the business and this person's membership must be approved by Arthur."""
    is_member = await connection.scalar(
        select(
            exists().where(
                memberships.c.user_id == user_id,
                memberships.c.business_id == business_id,
                memberships.c.approval_status == ApprovalStatus.APPROVED,
                businesses.c.business_id == memberships.c.business_id,
                businesses.c.approval_status == ApprovalStatus.APPROVED,
            )
        ).where(_not_pending(OwnerKind.BUSINESS, business_id))
    )
    if not is_member:
        raise RefusedError(RefusalReason.NOT_A_MEMBER)


async def admit(
    connection: AsyncConnection, admission: Admission, caller_key: str
) -> dict[str, Any] | None:
    """Runs G1-G5. Returns the first result if this idempotency key was seen before (I5)."""
    _check_keys(admission, caller_key)
    _check_transaction(admission)
    await check_people(connection, admission)
    stored = await connection.scalar(
        select(idempotency_keys.c.response).where(
            idempotency_keys.c.idempotency_key == admission.idempotency_key
        )
    )
    return dict(stored) if stored is not None else None


async def remember_result(
    connection: AsyncConnection,
    idempotency_key: str,
    request_id: uuid.UUID,
    response: dict[str, Any],
) -> None:
    """Keeps a request's first result under its idempotency key, for G5 to return on a repeat."""
    await connection.execute(
        idempotency_keys.insert().values(
            idempotency_key=idempotency_key,
            request_id=request_id,
            response=response,
            created_at=datetime.now(UTC),
        )
    )
