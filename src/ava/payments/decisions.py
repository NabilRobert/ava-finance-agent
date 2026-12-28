"""What the admin does with a request (D132): Setujui, Tolak, Batalkan and Dikembalikan.

Each takes the person's turn first, so two screens at once do it once. Pressing the same
button again changes nothing and names nobody to tell, so no one hears it twice.
"""

import secrets
import uuid
from collections.abc import Collection
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Final

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.payment_tables import payment_requests
from ava.content.tables import users
from ava.metadata.vocabulary import OwnerKind
from ava.parsing.plan_words import CODE_DIGITS
from ava.payments.periods import place_period, take_back_period
from ava.payments.requests import (
    PlanRequest,
    request_by_id,
    reread,
    settle_started,
    take_turn,
)
from ava.payments.vocabulary import (
    UNPAID_STATES,
    PlanRequestError,
    RequestProblem,
    RequestState,
)
from ava.request.gates import not_pending
from ava.request.owners import person_zone
from ava.whatsapp.notices import is_whatsapp_only

STARTS_BY_ITSELF_AFTER: Final = timedelta(days=3)  # a paid plan never waits for a code
# No code starts with 0, so a typed one keeps its digits, or ends in 0, so it never looks
# like a price: "paket 15000" is a parcel, never a code (ava/parsing/plan_words.py).
LOWEST_START: Final = 10 ** (CODE_DIGITS - 2)  # a code without its last digit
CODES: Final = 9 * LOWEST_START * 9
# Draws before giving up: with half of all codes used, 20 misses in a row are one in a million.
CODE_DRAWS: Final = 20


class NoSuchPlanRequestError(LookupError):
    """No request with that id, or its person asked to be deleted."""


@dataclass(frozen=True)
class Decision:
    """A request after the admin's action, and whom to tell."""

    request: PlanRequest
    telegram_user_id: int | None  # None: no Telegram, or nothing new to tell
    language: str | None  # None: the default language


async def approve(
    connection: AsyncConnection, request_id: uuid.UUID, now: datetime, starts_on: date | None
) -> Decision:
    """Makes the code, and the paid days from the day the plan starts by itself. It works
    with no proof, and after a rejection: the money in the bank is what counts."""
    request = await _locked(connection, request_id, now)
    if request.state in (RequestState.APPROVED, RequestState.ACTIVE):
        return await _nothing_new(connection, request)
    _require(request, UNPAID_STATES)
    today = now.astimezone(await person_zone(connection, request.user_id)).date()
    starts_by = today + STARTS_BY_ITSELF_AFTER
    await _keep_unused_code(connection, request, starts_by)
    await _decide(connection, request, RequestState.APPROVED, now)
    await place_period(connection, request, starts_by, now, starts_on)
    return await _something_new(connection, request)


async def reject(
    connection: AsyncConnection, request_id: uuid.UUID, reason: str, now: datetime
) -> Decision:
    """Turns the proof down with a reason the person reads; they may send a new one."""
    request = await _locked(connection, request_id, now)
    if request.state == RequestState.REJECTED:
        return await _nothing_new(connection, request)
    _require(request, [RequestState.PROOF_SENT])
    await _decide(connection, request, RequestState.REJECTED, now, reason)
    return await _something_new(connection, request)


async def undo(
    connection: AsyncConnection, request_id: uuid.UUID, now: datetime, starts_on: date | None
) -> Decision:
    """Ends what an approval opened, and keeps the record."""
    request = await _locked(connection, request_id, now)
    if request.state != RequestState.UNDONE:
        _require(request, [RequestState.APPROVED, RequestState.ACTIVE])
        await connection.execute(
            update(payment_requests)
            .where(payment_requests.c.request_id == request.request_id)
            .values(state=RequestState.UNDONE, decided_at=now, whatsapp_notice_due_at=None)
        )
        await take_back_period(connection, request, now, starts_on)
    return await _nothing_new(connection, await reread(connection, request))


async def mark_returned(
    connection: AsyncConnection, request_id: uuid.UUID, now: datetime
) -> Decision:
    """An extra payment was sent back. Only a note: the plan isn't touched."""
    request = await _locked(connection, request_id, now)
    if request.returned_at is None:
        await connection.execute(
            update(payment_requests)
            .where(payment_requests.c.request_id == request.request_id)
            .values(returned_at=now)
        )
    return await _nothing_new(connection, await reread(connection, request))


async def _locked(connection: AsyncConnection, request_id: uuid.UUID, now: datetime) -> PlanRequest:
    """The request as it is once the person's turn is taken. Someone who asked to be
    deleted is as good as gone: nothing of theirs is used in the grace period."""
    user_id = await connection.scalar(
        select(payment_requests.c.user_id).where(
            payment_requests.c.request_id == request_id,
            not_pending(OwnerKind.USER, payment_requests.c.user_id),
        )
    )
    if user_id is None:
        raise NoSuchPlanRequestError(str(request_id))
    await take_turn(connection, user_id)
    await settle_started(connection, now, user_id)
    request = await request_by_id(connection, request_id)
    if request is None:
        raise NoSuchPlanRequestError(str(request_id))
    return request


def _require(request: PlanRequest, states: Collection[RequestState]) -> None:
    if request.state not in states:
        raise PlanRequestError(RequestProblem.WRONG_STATE)


async def _decide(
    connection: AsyncConnection,
    request: PlanRequest,
    state: RequestState,
    now: datetime,
    reason: str | None = None,
) -> None:
    """An approval or a rejection. Someone Yosan can only answer on WhatsApp hears of it
    with their next reply there."""
    owes_whatsapp = await is_whatsapp_only(connection, request.user_id)
    await connection.execute(
        update(payment_requests)
        .where(payment_requests.c.request_id == request.request_id)
        .values(
            state=state,
            decided_at=now,
            reject_reason=reason,
            whatsapp_notice_due_at=now if owes_whatsapp else None,
        )
    )


async def _keep_unused_code(
    connection: AsyncConnection, request: PlanRequest, starts_by: date
) -> None:
    """Draws codes until the unique constraint takes one: no code is given out twice, even
    to two people approved at the same moment."""
    for _ in range(CODE_DRAWS):
        start, last = divmod(secrets.randbelow(CODES), 9)
        code = f"{LOWEST_START + start}{last + 1}"
        try:
            async with connection.begin_nested():
                await connection.execute(
                    update(payment_requests)
                    .where(payment_requests.c.request_id == request.request_id)
                    .values(code=code, starts_by=starts_by)
                )
        except IntegrityError:
            continue
        return
    raise RuntimeError("no unused plan code after several draws: raise CODE_DIGITS")


async def _something_new(connection: AsyncConnection, request: PlanRequest) -> Decision:
    person = (
        await connection.execute(
            select(users.c.telegram_user_id, users.c.language).where(
                users.c.user_id == request.user_id
            )
        )
    ).one()
    changed = await reread(connection, request)
    return Decision(changed, person.telegram_user_id, person.language)


async def _nothing_new(connection: AsyncConnection, request: PlanRequest) -> Decision:
    """The request as it is, with nobody to tell."""
    language = await connection.scalar(
        select(users.c.language).where(users.c.user_id == request.user_id)
    )
    return Decision(request, None, language)
