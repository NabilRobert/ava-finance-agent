"""Switching a paid plan on: the code from a chat, or the web's Aktifkan button (D134).

The plan is already due to start by itself (periods.py: first_day_from); this only brings it
forward. A code works on the account it was made for and no other. What is
said about a wrong one never tells whether it is someone else's.
"""

import uuid
from dataclasses import dataclass
from datetime import date, datetime
from typing import Final, Literal

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.payment_tables import payment_requests
from ava.limits.rate_limits import HourlyLimit
from ava.payments.periods import next_first_day, place_period, remove_period
from ava.payments.requests import (
    PlanRequest,
    newest_request,
    request_from,
    requests_with_days,
    reread,
    settle_started,
    take_turn,
)
from ava.payments.vocabulary import RequestState
from ava.plans.plan_starts import forget_untrue_starts, write_plan_start

# Codes a person may send in any hour. Theirs is on their page to copy, so a few tries are
# plenty; there are 81,000 codes to guess from.
CODE_TRIES_PER_HOUR: Final = 10
CODE_LIMIT: Final = HourlyLimit(CODE_TRIES_PER_HOUR, "plan code")

# On now; not this account's code; nothing waits for a code; or it was switched on before.
type ActivationStatus = Literal["active", "wrong_code", "no_code", "already_active"]


@dataclass(frozen=True)
class Activation:
    status: ActivationStatus
    active_until: date | None  # the paid days' last day; None for wrong_code and no_code


async def activate(
    connection: AsyncConnection,
    user_id: uuid.UUID,
    code: str | None,
    now: datetime,
    starts_on: date | None,
) -> Activation:
    """`code` is what a chat sent; None is the button, which needs none."""
    await take_turn(connection, user_id)
    await settle_started(connection, now, user_id)
    approved = await newest_request(connection, user_id, [RequestState.APPROVED])
    if approved is not None and code in (None, approved.code):
        return await _switch_on(connection, approved, now, starts_on)
    already = await _switched_on_before(connection, user_id, code)
    if already is not None:
        return Activation("already_active", already.last_day)
    return Activation("no_code" if approved is None else "wrong_code", None)


async def _switch_on(
    connection: AsyncConnection, request: PlanRequest, now: datetime, starts_on: date | None
) -> Activation:
    await remove_period(connection, request)  # or its own days would count as their plan
    first_day = await next_first_day(connection, request.user_id, None, now, starts_on)
    await place_period(connection, request, first_day, now)
    await connection.execute(
        update(payment_requests)
        .where(payment_requests.c.request_id == request.request_id)
        .values(state=RequestState.ACTIVE, whatsapp_notice_due_at=None)
    )
    await forget_untrue_starts(connection, request.user_id)  # the days may have moved (bug 275)
    await write_plan_start(connection, request.user_id, now, starts_on)  # D160: told at once
    active = await reread(connection, request)
    return Activation("active", active.last_day)


async def _switched_on_before(
    connection: AsyncConnection, user_id: uuid.UUID, code: str | None
) -> PlanRequest | None:
    """The person's own active request this code switched on; with no code, their newest.
    None when there is none."""
    if code is None:
        return await newest_request(connection, user_id, [RequestState.ACTIVE])
    row = (
        await connection.execute(
            requests_with_days().where(
                payment_requests.c.user_id == user_id,
                payment_requests.c.code == code,
                payment_requests.c.state == RequestState.ACTIVE,
            )
        )
    ).first()
    return None if row is None else request_from(row)
