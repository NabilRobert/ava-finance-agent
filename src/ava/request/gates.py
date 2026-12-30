"""The admission gates every request passes, in order, before Ava does any work (G1-G5).

A failed gate raises RefusedError with its reason code; the caller records
the refusal as metadata. The idempotency key is looked up last (G5), so a
refused request never uses up a key.
"""

import hashlib
import hmac
import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Final, Literal

from sqlalchemy import ColumnElement, exists, select
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from ava.agreement.acceptance import accepted_any_version, accepted_required_version
from ava.content.tables import (
    businesses,
    idempotency_keys,
    memberships,
    pending_deletions,
    users,
)
from ava.database.owner_scope import owner_for, scope_to
from ava.metadata.vocabulary import ApprovalStatus, OwnerKind, RefusalReason, RequestKind
from ava.parsing.amount import Currency
from ava.plans.named_days import NamedDays, named_days
from ava.plans.unpaid_facts import unpaid_facts
from ava.request.json_types import JsonObject

# What a request does with the person's data, for G3's Freeze check (D102). "record" adds
# something new or reaches the model (an entry, a receipt, a holding, a question): refused
# while frozen. "read" and "correct" (changing or deleting what they have, a report, a
# setting) stay open, as they are the person's rights. "pay" (signing up for a plan, sending a
# proof) is refused by a Freeze like "record", but stays open while an account is frozen for
# not paying (D160), which "record" is refused by too. Every caller says which, so no route
# is left open by a default.
type Use = Literal["read", "correct", "record", "pay"]
# The uses D102's Freeze refuses.
REFUSED_BY_A_FREEZE: Final = ("record", "pay")


@dataclass(frozen=True)
class UnpaidAccount:
    """Who is refused for not paying, and the days the reply may name."""

    user_id: uuid.UUID
    days: NamedDays


class RefusedError(Exception):
    def __init__(
        self,
        reason: RefusalReason,
        back_on: date | None = None,
        unpaid: UnpaidAccount | None = None,
    ) -> None:
        super().__init__(reason.value)
        self.reason = reason
        # The person's day it comes back, for a plan's limit (D129); None for the rest,
        # whose replies already say when ("tomorrow", "in a few minutes").
        self.back_on = back_on
        # Frozen for not paying (D160): since when, and the day a reply may name for the
        # deletion. None otherwise.
        self.unpaid = unpaid

    def unpaid_fields(self) -> dict[str, str | None]:
        """The refusal's dates for the frozen reply (D160); none unless frozen for not paying.
        Once the reply went, the chat sends them back (api/deletion_day.py)."""
        if self.unpaid is None:
            return {}
        days = self.unpaid.days
        deleted_on, turned_down_at = days.deleted_on, days.turned_down_at
        return {
            "user_id": str(self.unpaid.user_id),
            "frozen_on": days.frozen_on.isoformat(),
            "deleted_on": None if deleted_on is None else deleted_on.isoformat(),
            "turned_down_at": None if turned_down_at is None else turned_down_at.isoformat(),
        }


@dataclass(frozen=True)
class Transaction:
    """The entry a request records (G2). Each field is None when the request left it out,
    which G2 refuses."""

    entry_id: uuid.UUID | None
    transaction_name: str | None
    # Whole rupiah or yen; cents only for currencies that have them (D39). Never a float.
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


def not_pending(kind: OwnerKind, owner_id: object) -> ColumnElement[bool]:
    """During the deletion grace period Ava uses nothing of the owner's (phase 4, 7): a
    condition to add to any query that reads or changes what an owner has."""
    return ~exists().where(
        pending_deletions.c.owner_kind == kind, pending_deletions.c.owner_id == owner_id
    )


async def check_people(
    connection: AsyncConnection, admission: Admission, use: Use, *, starts_on: date | None
) -> None:
    """G3: the user exists and is let in (at once since D78), accepted the agreement (D35), and
    they aren't frozen if the request records or pays (D102), nor frozen for not paying (D160)
    if it records. `starts_on` is the plans' start (AVA_PLANS_START_ON); None: plans off.

    G4: a business request comes from a member.

    Reads (listing entries) run only these two gates: they record nothing, so they
    need no idempotency key.
    """
    person = (
        await connection.execute(
            select(
                users.c.approval_status,
                users.c.telegram_user_id,
                users.c.frozen_at,
                accepted_required_version(users.c.user_id).label("has_accepted"),
                accepted_any_version(users.c.user_id).label("has_accepted_before"),
            ).where(
                users.c.user_id == admission.user_id,
                not_pending(OwnerKind.USER, admission.user_id),
            )
        )
    ).first()
    status = None if person is None else person.approval_status
    if status == ApprovalStatus.PENDING:
        raise RefusedError(RefusalReason.AWAITING_APPROVAL)  # a web sign-up not yet on a chat (D94)
    if person is None or status != ApprovalStatus.APPROVED:
        raise RefusedError(RefusalReason.UNKNOWN_USER)
    # D35, D139: everyone must have accepted the newest agreement that needs it. WhatsApp and
    # the web ask before they send anything, but a tab left open wouldn't. Someone with no
    # Telegram and no acceptance at all is made-up data (the synthetic world, the tests), as
    # signing up on the web or on WhatsApp always records one.
    is_asked = person.telegram_user_id is not None or person.has_accepted_before
    if is_asked and not person.has_accepted:
        raise RefusedError(RefusalReason.AGREEMENT_NEEDED)
    if person.frozen_at is not None and use in REFUSED_BY_A_FREEZE:
        raise RefusedError(RefusalReason.FROZEN)
    if use == "record" and starts_on is not None:
        await _refuse_if_unpaid(connection, admission.user_id, starts_on)
    if admission.business_id is not None:
        await _check_membership(connection, admission.user_id, admission.business_id)
    # Past G3 and G4 the owner is known: row-level security shows only their rows (D38).
    owner = owner_for(admission.user_id, admission.business_id)
    await scope_to(connection, owner, admission.user_id)


async def _refuse_if_unpaid(
    connection: AsyncConnection, user_id: uuid.UUID, starts_on: date
) -> None:
    """D160: nothing is recorded or answered while frozen for not paying, unless a proof waits
    for the admin. Worked out from the dates each time, so a payment opens it at once."""
    facts = await unpaid_facts(connection, user_id, datetime.now(UTC), starts_on)
    plan, days = facts.plan, named_days(facts)
    if plan is None or days is None or plan.reason != "unpaid" or plan.is_proof_waiting:
        return
    raise RefusedError(RefusalReason.UNPAID, unpaid=UnpaidAccount(user_id, days))


async def is_pending_deletion(connection: AsyncConnection, user_id: uuid.UUID) -> bool:
    """For the routes outside the gates that change a person's settings or links."""
    return not await connection.scalar(select(not_pending(OwnerKind.USER, user_id)))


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
        ).where(not_pending(OwnerKind.BUSINESS, business_id))
    )
    if not is_member:
        raise RefusedError(RefusalReason.NOT_A_MEMBER)


def stored_key(admission: Admission, kind: RequestKind) -> str:
    """The idempotency key as kept: the caller's key scoped to its person, ledger and kind of
    request, hashed. Two people (or a draft and a question) sending the same key never get
    each other's result, and any key fits the column."""
    assert admission.idempotency_key is not None  # checked by G1
    scope = f"{kind}\n{admission.user_id}\n{admission.business_id}\n{admission.idempotency_key}"
    return hashlib.sha256(scope.encode()).hexdigest()


async def admit(
    connection: AsyncConnection,
    admission: Admission,
    caller_key: str,
    kind: RequestKind,
    *,
    starts_on: date | None,
) -> JsonObject | None:
    """Runs G1-G5. Returns the first result if this idempotency key was seen before (I5);
    None for a new key, so the request goes ahead. Every kind here records or asks."""
    _check_keys(admission, caller_key)
    _check_transaction(admission)
    await check_people(connection, admission, "record", starts_on=starts_on)
    return await _stored_response(connection, stored_key(admission, kind))


async def _stored_response(connection: AsyncConnection, key: str) -> JsonObject | None:
    """The result kept under the key; None when no request has used it yet."""
    stored = await connection.scalar(
        select(idempotency_keys.c.response).where(idempotency_keys.c.idempotency_key == key)
    )
    return dict(stored) if stored is not None else None


async def first_result(
    engine: AsyncEngine, admission: Admission, kind: RequestKind
) -> JsonObject | None:
    """After a unique-key clash: the result of the copy of this request that got there first.
    None when nothing is kept under the key, so the clash was over something else."""
    async with engine.connect() as connection:
        return await _stored_response(connection, stored_key(admission, kind))


async def remember_result(
    connection: AsyncConnection,
    admission: Admission,
    kind: RequestKind,
    request_id: uuid.UUID,
    response: Mapping[str, object],
) -> None:
    """Keeps a request's first result under its idempotency key, for G5 to return on a repeat."""
    await connection.execute(
        idempotency_keys.insert().values(
            idempotency_key=stored_key(admission, kind),
            request_id=request_id,
            response=response,
            created_at=datetime.now(UTC),
        )
    )
