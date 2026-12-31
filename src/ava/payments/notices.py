"""What a person is told about their plan with WhatsApp's next reply (D134, D141, W1), also
when they have Telegram, where the same decision was told at once.

`decisions.py` marks the request when the admin decides. Whatever the person does about it
(the code, a new proof, a cancel) clears the mark, so nothing stale is told. A plan that
began by itself before they wrote again is told as begun, not with a code to send.

Money sent back (D146) is told beside the decision, with a mark of its own that nothing but
telling it clears: whatever they do next, the money is still on its way to them.
"""

import uuid
from dataclasses import dataclass
from datetime import date, datetime
from typing import Final, Literal, cast

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.payment_tables import payment_requests
from ava.payments.admin_filters import admins_day
from ava.payments.requests import request_from, requests_with_days, settle_started
from ava.payments.vocabulary import RequestState, is_code_live
from ava.plans.named_days import deletion_day_if_frozen

type ToldState = Literal["approved", "rejected", "undone", "active"]
TOLD_STATES: Final = (
    RequestState.APPROVED,
    RequestState.REJECTED,
    RequestState.UNDONE,
    RequestState.ACTIVE,
)


@dataclass(frozen=True)
class PlanNotice:
    state: ToldState
    code: str | None  # None unless approved
    reason: str | None  # None unless rejected
    active_until: date | None  # None once rejected or undone
    starts_by: date | None  # when it starts without the code; None unless approved
    # The deletion day as it is now. None unless rejected or undone while the account is frozen
    # for not paying (D160).
    deleted_on: date | None
    due_at: datetime  # names the notice, so marking it told touches no newer one


@dataclass(frozen=True)
class ReturnNotice:
    request_id: uuid.UUID  # a request is returned once, so it names the notice
    months: int
    returned_on: date  # on the admin's calendar, as the income's CSV has it


async def owed_plan_notice(
    connection: AsyncConnection, user_id: uuid.UUID, now: datetime, starts_on: date | None
) -> PlanNotice | None:
    """The newest decision they haven't heard of; None when they have."""
    await settle_started(connection, now, user_id)  # approved, or begun since?
    row = (
        await connection.execute(
            requests_with_days()
            .add_columns(payment_requests.c.whatsapp_notice_due_at)
            .where(
                payment_requests.c.user_id == user_id,
                payment_requests.c.whatsapp_notice_due_at.is_not(None),
                payment_requests.c.state.in_(TOLD_STATES),
            )
            .order_by(payment_requests.c.whatsapp_notice_due_at.desc())
            .limit(1)
        )
    ).first()
    if row is None:
        return None
    request = request_from(row)
    is_approved = is_code_live(request.state)
    is_refused = request.state in (RequestState.REJECTED, RequestState.UNDONE)
    deleted_on = (
        await deletion_day_if_frozen(connection, user_id, now, starts_on) if is_refused else None
    )
    return PlanNotice(
        state=cast("ToldState", request.state.value),  # one of TOLD_STATES, by the query
        code=request.code if is_approved else None,
        starts_by=request.starts_by if is_approved else None,
        reason=request.reject_reason,
        active_until=request.last_day,
        deleted_on=deleted_on,
        due_at=row.whatsapp_notice_due_at,
    )


async def mark_plan_notice_told(
    connection: AsyncConnection, user_id: uuid.UUID, due_at: datetime
) -> None:
    """This notice, and any older one, reached the person."""
    await connection.execute(
        update(payment_requests)
        .where(
            payment_requests.c.user_id == user_id,
            payment_requests.c.whatsapp_notice_due_at <= due_at,
        )
        .values(whatsapp_notice_due_at=None)
    )


async def owed_return_notices(
    connection: AsyncConnection, user_id: uuid.UUID
) -> list[ReturnNotice]:
    """The money sent back that they haven't heard of, oldest first."""
    rows = await connection.execute(
        select(
            payment_requests.c.request_id,
            payment_requests.c.months,
            payment_requests.c.returned_at,
        )
        .where(
            payment_requests.c.user_id == user_id,
            payment_requests.c.whatsapp_return_due_at.is_not(None),
        )
        .order_by(payment_requests.c.whatsapp_return_due_at)
    )
    return [ReturnNotice(row.request_id, row.months, admins_day(row.returned_at)) for row in rows]


async def mark_returns_told(
    connection: AsyncConnection, user_id: uuid.UUID, request_ids: list[uuid.UUID]
) -> None:
    await connection.execute(
        update(payment_requests)
        .where(
            payment_requests.c.user_id == user_id, payment_requests.c.request_id.in_(request_ids)
        )
        .values(whatsapp_return_due_at=None)
    )
