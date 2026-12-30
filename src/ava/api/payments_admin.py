"""The admin's Pembayaran section (D132). The work is in ava/payments/.

GET  /v1/admin/payments?view=&status=&when=&channel=&q=&before=   the list, and pay_to
GET  /v1/admin/payments/waiting-proofs                    how many wait, for the menu's badge
GET  /v1/admin/payments/{request_id}/proofs/{proof_id}    one proof, opened
POST /v1/admin/payments/{request_id}/approve              Setujui
POST /v1/admin/payments/{request_id}/reject               Tolak, with a reason
POST /v1/admin/payments/{request_id}/undo                 Batalkan
POST /v1/admin/payments/{request_id}/returned             Dikembalikan, once

Both keys, as on every admin route. They work while plans are off, so the bank details can
be checked on the page before anyone can pay to them. Each action is logged by the
request's id, never with a name, a code or a reason.
"""

import logging
import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response

from ava.api.payments import NO_STORE, proof_keeper
from ava.api.payments_models import (
    DecisionResponse,
    PaymentFilters,
    PaymentListResponse,
    RejectBody,
    WaitingProofsResponse,
    item_response,
    request_response,
)
from ava.api.people import admin_only
from ava.api.proof_answer import proof_answer
from ava.api.shared import state_of
from ava.payments.admin_list import list_payments
from ava.payments.decisions import (
    Decision,
    approve,
    mark_returned,
    reject,
    undo,
)
from ava.payments.proof_alert import count_waiting_proofs

log = logging.getLogger(__name__)
router = APIRouter(prefix="/v1/admin/payments", dependencies=[Depends(admin_only)])


@router.get("", response_model=PaymentListResponse)
async def payments(
    request: Request, response: Response, chosen: Annotated[PaymentFilters, Query()]
) -> PaymentListResponse:
    response.headers.update(NO_STORE)
    setup = state_of(request).payments
    async with state_of(request).engine.begin() as connection:
        page = await list_payments(connection, chosen.query(), datetime.now(UTC), setup.starts_on)
    return PaymentListResponse(
        items=[item_response(item) for item in page.items],
        next=page.next,
        pay_to=None if setup.account is None else setup.account.shown(),
    )


@router.get("/waiting-proofs", response_model=WaitingProofsResponse)
async def waiting_proofs(request: Request) -> WaitingProofsResponse:
    """A route of its own, as the menu asks on every page: no list, and no bank details."""
    async with state_of(request).engine.connect() as connection:
        return WaitingProofsResponse(waiting=await count_waiting_proofs(connection))


@router.get("/{request_id}/proofs/{proof_id}", response_model=None)
async def proof(request: Request, request_id: uuid.UUID, proof_id: uuid.UUID) -> Response:
    state = state_of(request)
    async with state.engine.begin() as connection:
        return await proof_answer(connection, (request_id, proof_id), proof_keeper(state), None)


@router.post("/{request_id}/approve", response_model=DecisionResponse)
async def approve_payment(request: Request, request_id: uuid.UUID) -> DecisionResponse:
    starts_on = state_of(request).payments.starts_on
    async with state_of(request).engine.begin() as connection:
        decision = await approve(connection, request_id, datetime.now(UTC), starts_on)
    return _answered("approved", decision)


@router.post("/{request_id}/reject", response_model=DecisionResponse)
async def reject_payment(
    request: Request, request_id: uuid.UUID, body: RejectBody
) -> DecisionResponse:
    starts_on = state_of(request).payments.starts_on
    async with state_of(request).engine.begin() as connection:
        decision = await reject(connection, request_id, body.reason, datetime.now(UTC), starts_on)
    return _answered("rejected", decision)


@router.post("/{request_id}/undo", response_model=DecisionResponse)
async def undo_payment(request: Request, request_id: uuid.UUID) -> DecisionResponse:
    starts_on = state_of(request).payments.starts_on
    async with state_of(request).engine.begin() as connection:
        decision = await undo(connection, request_id, datetime.now(UTC), starts_on)
    return _answered("undid", decision)


@router.post("/{request_id}/returned", response_model=DecisionResponse)
async def payment_returned(request: Request, request_id: uuid.UUID) -> DecisionResponse:
    async with state_of(request).engine.begin() as connection:
        decision = await mark_returned(connection, request_id, datetime.now(UTC))
    return _answered("marked as returned", decision)


def _answered(action: str, decision: Decision) -> DecisionResponse:
    log.info("the admin %s plan request %s", action, decision.request.request_id)
    return DecisionResponse(
        request=request_response(decision.request),
        telegram_user_id=decision.telegram_user_id,
        language=decision.language,
        deleted_on=decision.deleted_on,
        is_opened=decision.is_opened,
    )
