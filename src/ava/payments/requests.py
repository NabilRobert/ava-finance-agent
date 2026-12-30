"""Signing up for a paid plan, and cancelling (D132).

Everything that changes a person's requests first locks the person's row (`take_turn`), so
two calls at once run one after the other and the second sees what the first did.
"""

import uuid
from collections.abc import Collection
from dataclasses import dataclass
from datetime import date, datetime
from typing import Final

from sqlalchemy import Date, Select, cast, exists, func, select, update
from sqlalchemy.engine import Row
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.account_tables import account_emails
from ava.content.contact_tables import contact_numbers
from ava.content.payment_tables import payment_proofs, payment_requests
from ava.content.plan_tables import paid_periods
from ava.content.tables import users
from ava.entries.receipt_room import BYTES_PER_MB, QUOTA_WINDOW
from ava.metadata.vocabulary import RefusalReason
from ava.payments.vocabulary import (
    OPEN_STATES,
    UNPAID_STATES,
    PlanRequestError,
    RequestProblem,
    RequestState,
)
from ava.people.default_zone import DEFAULT_TIME_ZONE
from ava.plans.catalog import PLANS, PlanName, price_of
from ava.request.gates import RefusedError

MAX_PROOFS_PER_TRY: Final = 3  # one transfer's photos; counted again after a rejection
# Ten of the largest PDFs, so more than three full tries. A cancel or a rejection starts a
# new try, so the limit per try alone would let one person fill the server's disk.
PROOF_BYTES_PER_DAY: Final = 20 * BYTES_PER_MB
# More than anyone changing their mind needs. Each sign-up stays as a row in the admin's
# history, so without a limit signing up and cancelling in a loop would bury the others.
SIGN_UPS_PER_DAY: Final = 5


@dataclass(frozen=True)
class PlanRequest:
    """One sign-up for a paid plan, with the days it opened."""

    request_id: uuid.UUID
    user_id: uuid.UUID
    plan: PlanName
    months: int
    amount_minor: int  # whole rupiah (D39)
    currency: str
    state: RequestState
    created_at: datetime
    proof_sent_at: datetime | None  # the first proof, removed or not; None: none was sent
    decided_at: datetime | None  # None: never approved, rejected or closed
    reject_reason: str | None  # None: not rejected
    code: str | None  # None: never approved
    starts_by: date | None  # None: never approved
    period_id: uuid.UUID | None  # None: no paid days, before approval or after an undo
    first_day: date | None  # the paid days; None with no period
    last_day: date | None
    returned_at: datetime | None  # None: nothing sent back
    proofs_in_try: int  # proofs since the last decision


_PROOFS_IN_TRY = (
    select(func.count())
    .select_from(payment_proofs)
    .where(
        payment_proofs.c.request_id == payment_requests.c.request_id,
        payment_proofs.c.created_at
        >= func.coalesce(payment_requests.c.decided_at, payment_requests.c.created_at),
    )
    .scalar_subquery()
)


def requests_with_days() -> Select[tuple[object, ...]]:
    """Every request with the days it opened: add a filter, then `request_from` each row."""
    return select(
        payment_requests,
        paid_periods.c.first_day,
        paid_periods.c.last_day,
        _PROOFS_IN_TRY.label("proofs_in_try"),
    ).outerjoin(paid_periods, paid_periods.c.period_id == payment_requests.c.period_id)


def request_from(row: Row[tuple[object, ...]]) -> PlanRequest:
    return PlanRequest(
        request_id=row.request_id,
        user_id=row.user_id,
        plan=PlanName(row.plan),
        months=row.months,
        amount_minor=row.amount_minor,
        currency=row.currency,
        state=RequestState(row.state),
        created_at=row.created_at,
        proof_sent_at=row.proof_sent_at,
        decided_at=row.decided_at,
        reject_reason=row.reject_reason,
        code=row.code,
        starts_by=row.starts_by,
        period_id=row.period_id,
        first_day=row.first_day,
        last_day=row.last_day,
        returned_at=row.returned_at,
        proofs_in_try=row.proofs_in_try,
    )


async def take_turn(connection: AsyncConnection, user_id: uuid.UUID) -> None:
    """Holds the person's row until this transaction ends. Not the full lock, so saving an
    entry, which only refers to the person, never waits for it."""
    await connection.execute(
        select(users.c.user_id).where(users.c.user_id == user_id).with_for_update(key_share=True)
    )


async def settle_started(
    connection: AsyncConnection, now: datetime, user_id: uuid.UUID | None = None
) -> None:
    """Marks approved requests active once their day has come, for one person or (None) for
    everyone. Their paid days already began on that day: they were written when the request
    was approved, so nobody's plan waits for this. Call it before reading a state."""
    zone = func.coalesce(users.c.time_zone, DEFAULT_TIME_ZONE)
    their_today = cast(func.timezone(zone, now), Date)
    due = [
        payment_requests.c.user_id == users.c.user_id,
        payment_requests.c.state == RequestState.APPROVED,
        payment_requests.c.starts_by <= their_today,
    ]
    if user_id is not None:
        due.append(payment_requests.c.user_id == user_id)
    await connection.execute(update(payment_requests).where(*due).values(state=RequestState.ACTIVE))


async def newest_request(
    connection: AsyncConnection,
    user_id: uuid.UUID,
    states: Collection[RequestState] = tuple(RequestState),
) -> PlanRequest | None:
    """The person's newest request in one of `states`; None when there is none."""
    row = (
        await connection.execute(
            requests_with_days()
            .where(payment_requests.c.user_id == user_id, payment_requests.c.state.in_(states))
            .order_by(payment_requests.c.created_at.desc())
            .limit(1)
        )
    ).first()
    return None if row is None else request_from(row)


async def request_by_id(connection: AsyncConnection, request_id: uuid.UUID) -> PlanRequest | None:
    row = (
        await connection.execute(
            requests_with_days().where(payment_requests.c.request_id == request_id)
        )
    ).first()
    return None if row is None else request_from(row)


async def reread(connection: AsyncConnection, request: PlanRequest) -> PlanRequest:
    """The request after a change in this transaction."""
    changed = await request_by_id(connection, request.request_id)
    if changed is None:  # locked by take_turn, so it can't have gone
        raise LookupError("a plan request vanished while it was being changed")
    return changed


async def has_email(connection: AsyncConnection, user_id: uuid.UUID) -> bool:
    found = await connection.scalar(select(exists().where(account_emails.c.user_id == user_id)))
    return bool(found)


async def has_username(connection: AsyncConnection, user_id: uuid.UUID) -> bool:
    """Whether they chose a Yosan username (D144): the admin finds a payer by it."""
    chosen = await connection.scalar(
        select(users.c.yosan_username).where(users.c.user_id == user_id)
    )
    return chosen is not None


async def has_contact_number(connection: AsyncConnection, user_id: uuid.UUID) -> bool:
    """Whether the operator can reach them if something goes wrong (D153)."""
    found = await connection.scalar(select(exists().where(contact_numbers.c.user_id == user_id)))
    return bool(found)


async def sign_up(
    connection: AsyncConnection,
    user_id: uuid.UUID,
    choice: tuple[PlanName, int],
    now: datetime,
    can_pay: bool,
) -> PlanRequest:
    """Opens a request for `choice`, a plan and its months, at today's price."""
    if not can_pay:
        raise PlanRequestError(RequestProblem.PAYMENT_UNAVAILABLE)
    # One step at a time, the email first: it is the older rule, so whoever was asked for one
    # before still is, and the username, one tap with its suggestion, comes after.
    if not await has_email(connection, user_id):
        raise PlanRequestError(RequestProblem.NEEDS_EMAIL)
    if not await has_username(connection, user_id):
        raise PlanRequestError(RequestProblem.NEEDS_USERNAME)
    await take_turn(connection, user_id)
    await settle_started(connection, now, user_id)
    if await newest_request(connection, user_id, OPEN_STATES) is not None:
        raise PlanRequestError(RequestProblem.ALREADY_OPEN)
    if not await has_contact_number(connection, user_id):  # in the turn: removing takes it too
        raise PlanRequestError(RequestProblem.NEEDS_CONTACT_NUMBER)
    await _check_sign_ups(connection, user_id, now)
    name, months = choice
    plan, request_id = PLANS[name], uuid.uuid4()
    await connection.execute(
        payment_requests.insert().values(
            request_id=request_id,
            user_id=user_id,
            plan=name,
            months=months,
            amount_minor=price_of(plan, months),
            currency=plan.currency,
            state=RequestState.WAITING_PAYMENT,
            created_at=now,
        )
    )
    opened = await request_by_id(connection, request_id)
    if opened is None:
        raise LookupError("a plan request vanished while it was being made")
    return opened


async def _check_sign_ups(connection: AsyncConnection, user_id: uuid.UUID, now: datetime) -> None:
    """Refuses a sign-up past the person's limit for the last 24 hours, cancelled ones too."""
    opened = await connection.scalar(
        select(func.count())
        .select_from(payment_requests)
        .where(
            payment_requests.c.user_id == user_id,
            payment_requests.c.created_at >= now - QUOTA_WINDOW,
        )
    )
    if (opened or 0) >= SIGN_UPS_PER_DAY:
        raise RefusedError(RefusalReason.RATE_LIMITED)


async def cancel(connection: AsyncConnection, user_id: uuid.UUID, now: datetime) -> PlanRequest:
    """The person's own cancel, until it is approved. The record stays."""
    request = await unpaid_request(connection, user_id, now)
    await connection.execute(
        update(payment_requests)
        .where(payment_requests.c.request_id == request.request_id)
        .values(state=RequestState.CANCELLED, decided_at=now, whatsapp_notice_due_at=None)
    )
    return await reread(connection, request)


async def unpaid_request(
    connection: AsyncConnection, user_id: uuid.UUID, now: datetime
) -> PlanRequest:
    """The person's open request while it can still take a proof or a cancel, with their
    turn taken."""
    await take_turn(connection, user_id)
    await settle_started(connection, now, user_id)
    request = await newest_request(connection, user_id, OPEN_STATES)
    if request is None:
        raise PlanRequestError(RequestProblem.NO_OPEN_REQUEST)
    if request.state not in UNPAID_STATES:
        raise PlanRequestError(RequestProblem.ALREADY_APPROVED)
    return request
