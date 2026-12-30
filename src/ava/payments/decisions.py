"""What the admin does with a request (D132): Setujui, Tolak, Batalkan and Dikembalikan.

Each takes the person's turn first, so two screens at once do it once. Pressing the same
button again changes nothing and names nobody to tell, so no one hears it twice.

Each one is told on every channel the person has (D141, D146): the web back end sends
Telegram's message, WhatsApp says it with their next reply (notices.py), and the web's bell
shows it. A return has a WhatsApp mark of its own, so an undo followed by a return tells both.
"""

import secrets
import uuid
from collections.abc import Collection
from dataclasses import dataclass, replace
from datetime import date, datetime
from typing import Final

from sqlalchemy import exists, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.bell.kinds import NoticeKind, NoticeValue
from ava.bell.person_notices import add_notice
from ava.content.payment_tables import kept_payments, payment_requests
from ava.content.tables import users
from ava.metadata.vocabulary import OwnerKind
from ava.offered_languages import handed_out_language
from ava.parsing.plan_words import CODE_DIGITS
from ava.payments.admin_filters import admins_day
from ava.payments.periods import next_first_day, place_period, take_back_period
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
from ava.plans.named_days import deletion_day_if_frozen
from ava.plans.plan_starts import (
    forget_untrue_starts,
    mark_opened_told,
    opens_a_frozen_account,
    write_approval_start,
)
from ava.plans.reminder_kinds import ReminderKind
from ava.request.gates import not_pending
from ava.whatsapp.notices import has_whatsapp

# No code starts with 0, so a typed one keeps its digits, or ends in 0, so it never looks
# like a price: "paket 15000" is a parcel, never a code (ava/parsing/plan_words.py).
LOWEST_START: Final = 10 ** (CODE_DIGITS - 2)  # a code without its last digit
CODES: Final = 9 * LOWEST_START * 9
# Draws before giving up: with half of all codes used, 20 misses in a row are one in a million.
CODE_DRAWS: Final = 20
# Money can only go back once some may have come. Cancelled is here too: people pay, then cancel.
RETURNABLE_STATES: Final = frozenset(RequestState) - {RequestState.WAITING_PAYMENT}


class NoSuchPlanRequestError(LookupError):
    """No request with that id, or its person asked to be deleted."""


@dataclass(frozen=True)
class Decision:
    """A request after the admin's action, and whom to tell."""

    request: PlanRequest
    telegram_user_id: int | None  # None: no Telegram, or nothing new to tell
    language: str | None  # None: the default language
    # The deletion day after a rejection or an undo (D160). None: any other action, the account
    # isn't frozen for not paying, or no day can be named.
    deleted_on: date | None = None
    is_opened: bool = False  # Telegram is told the frozen account is open: nothing to press


async def approve(
    connection: AsyncConnection, request_id: uuid.UUID, now: datetime, starts_on: date | None
) -> Decision:
    """Makes the code, and the paid days from the day the plan starts by itself. It works
    with no proof, and after a rejection: the money in the bank is what counts."""
    request = await _locked(connection, request_id, now)
    if request.state in (RequestState.APPROVED, RequestState.ACTIVE):
        return await _nothing_new(connection, request)
    _require(request, UNPAID_STATES)
    is_opening = await opens_a_frozen_account(connection, request, now, starts_on)  # bug 288
    starts_by = await next_first_day(connection, request.user_id, now, now, starts_on)
    await _keep_unused_code(connection, request, starts_by)
    await _decide(connection, request, RequestState.APPROVED, now)
    await place_period(connection, request, starts_by, now)
    decision = await _something_new(connection, request, NoticeKind.PAYMENT_APPROVED)
    # D160: told at once when the days begin today, or the approval opens a frozen account.
    told = await write_approval_start(
        connection, request.user_id, now, starts_on, is_opening=is_opening
    )
    if told == ReminderKind.ACTIVE_AGAIN:
        await _skip_approved_email(connection, request.request_id, now)
    if decision.telegram_user_id is None:
        return decision
    return replace(
        decision,
        is_opened=await mark_opened_told(
            connection, request.user_id, decision.request.last_day, now
        ),
    )


async def _skip_approved_email(
    connection: AsyncConnection, request_id: uuid.UUID, now: datetime
) -> None:
    """Bug 281: an account the approval opened gets one email, "active again", which says
    it all; the "approved" one is marked sent so it never goes too."""
    await connection.execute(
        update(payment_requests)
        .where(payment_requests.c.request_id == request_id)
        .values(approved_emailed_at=now)
    )


async def reject(
    connection: AsyncConnection,
    request_id: uuid.UUID,
    reason: str,
    now: datetime,
    starts_on: date | None,
) -> Decision:
    """Turns the proof down with a reason the person reads; they may send a new one."""
    request = await _locked(connection, request_id, now)
    if request.state == RequestState.REJECTED:
        return await _nothing_new(connection, request)
    _require(request, [RequestState.PROOF_SENT])
    await _decide(connection, request, RequestState.REJECTED, now, reason)
    deleted_on = await deletion_day_if_frozen(connection, request.user_id, now, starts_on)
    return await _something_new(connection, request, NoticeKind.PAYMENT_REJECTED, deleted_on)


async def undo(
    connection: AsyncConnection, request_id: uuid.UUID, now: datetime, starts_on: date | None
) -> Decision:
    """Ends what an approval opened, and keeps the record."""
    request = await _locked(connection, request_id, now)
    if request.state == RequestState.UNDONE:
        return await _nothing_new(connection, request)
    _require(request, [RequestState.APPROVED, RequestState.ACTIVE])
    await _decide(connection, request, RequestState.UNDONE, now)
    await take_back_period(connection, request, now, starts_on)
    await forget_untrue_starts(connection, request.user_id)  # bug 275
    deleted_on = await deletion_day_if_frozen(connection, request.user_id, now, starts_on)
    return await _something_new(connection, request, NoticeKind.PAYMENT_UNDONE, deleted_on)


async def mark_returned(
    connection: AsyncConnection, request_id: uuid.UUID, now: datetime
) -> Decision:
    """Money was sent back, and the person is told. The plan and the income stay as they are:
    after a payment made twice the plan is kept, and only an undo takes it back (D146)."""
    request = await _locked(connection, request_id, now)
    if request.returned_at is not None:
        return await _nothing_new(connection, request)
    _require(request, RETURNABLE_STATES)
    owes_whatsapp = await has_whatsapp(connection, request.user_id)
    await connection.execute(
        update(payment_requests)
        .where(payment_requests.c.request_id == request.request_id)
        .values(returned_at=now, whatsapp_return_due_at=now if owes_whatsapp else None)
    )
    return await _something_new(connection, request, NoticeKind.PAYMENT_RETURNED)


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
    """Writes the decision down, owed to WhatsApp's next reply when a chat is connected."""
    owes_whatsapp = await has_whatsapp(connection, request.user_id)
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
    """Draws codes until one is unused: the unique constraint stops two people approved at the
    same moment, and a deleted person's record still holds theirs (D145)."""
    for _ in range(CODE_DRAWS):
        start, last = divmod(secrets.randbelow(CODES), 9)
        code = f"{LOWEST_START + start}{last + 1}"
        try:
            async with connection.begin_nested():
                taken = await connection.execute(
                    update(payment_requests)
                    .where(
                        payment_requests.c.request_id == request.request_id,
                        ~exists().where(kept_payments.c.code == code),
                    )
                    .values(code=code, starts_by=starts_by)
                )
        except IntegrityError:
            continue
        if taken.rowcount == 1:
            return
    raise RuntimeError("no unused plan code after several draws: raise CODE_DIGITS")


async def _something_new(
    connection: AsyncConnection,
    request: PlanRequest,
    kind: NoticeKind,
    deleted_on: date | None = None,
) -> Decision:
    """The changed request, on the person's bell too, and their Telegram for the web to tell.
    `deleted_on`: as Decision's."""
    person = (
        await connection.execute(
            select(users.c.telegram_user_id, handed_out_language()).where(
                users.c.user_id == request.user_id
            )
        )
    ).one()
    changed = await reread(connection, request)
    values = _bell_values(changed, kind)
    if deleted_on is not None:
        values["deleted_on"] = deleted_on.isoformat()
    await add_notice(connection, request.user_id, kind, values)
    return Decision(changed, person.telegram_user_id, person.language, deleted_on)


def _bell_values(request: PlanRequest, kind: NoticeKind) -> dict[str, NoticeValue]:
    """What the bell's words need (bell/kinds.py); the code stays on the Paket page."""
    if kind == NoticeKind.PAYMENT_RETURNED and request.returned_at is not None:
        return {
            "request_id": str(request.request_id),
            "plan": request.plan,
            "months": request.months,
            "returned_on": _iso(admins_day(request.returned_at)),
        }
    is_waiting_to_start = request.state == RequestState.APPROVED
    values: dict[str, NoticeValue] = {
        "request_id": str(request.request_id),
        "plan": request.plan,
        "months": request.months,
        "starts_by": _iso(request.starts_by) if is_waiting_to_start else None,
        "active_until": _iso(request.last_day),
    }
    if request.reject_reason is not None:
        values["reason"] = request.reject_reason
    return values


def _iso(day: date | None) -> str | None:
    return None if day is None else day.isoformat()


async def _nothing_new(connection: AsyncConnection, request: PlanRequest) -> Decision:
    """The request as it is, with nobody to tell."""
    language = await connection.scalar(
        select(handed_out_language()).where(users.c.user_id == request.user_id)
    )
    # The column is typed object (offered_languages.handed_out_language); it holds text or NULL.
    return Decision(request, None, language if isinstance(language, str) else None)
