"""The admin's Pembayaran section (D132). The work is in ava/payments/.

GET  /v1/admin/payments?view=&q=&before=                  waiting, ending or history
GET  /v1/admin/payments/{request_id}/proofs/{proof_id}    one proof, opened
POST /v1/admin/payments/{request_id}/approve              Setujui
POST /v1/admin/payments/{request_id}/reject               Tolak, with a reason
POST /v1/admin/payments/{request_id}/undo                 Batalkan
POST /v1/admin/payments/{request_id}/returned             Dikembalikan: only a note

Both keys, as on every admin route. They work while plans are off, so the bank details can
be checked on the page before anyone can pay to them. Each action is logged by the
request's id, never with a name, a code or a reason.
"""

import logging
import uuid
from datetime import UTC, datetime
from typing import Annotated, Final

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response

from ava.api.payments import NO_STORE, proof_keeper
from ava.api.payments_models import (
    DecisionResponse,
    PaymentListResponse,
    RejectBody,
    item_response,
    request_response,
)
from ava.api.people import admin_only
from ava.api.receipts import SAFE_FILE_HEADERS
from ava.api.shared import state_of
from ava.entries.receipts import EXTENSIONS, DamagedFileError
from ava.payments.admin_list import PaymentQuery, PaymentView, list_payments
from ava.payments.decisions import (
    Decision,
    approve,
    mark_returned,
    reject,
    undo,
)
from ava.payments.proofs import open_proof

log = logging.getLogger(__name__)
router = APIRouter(prefix="/v1/admin/payments", dependencies=[Depends(admin_only)])
MAX_SEARCH_CHARS: Final = 100  # longer than any name kept
NOT_FOUND: Final = 404
GONE: Final = 410
NO_SUCH_PROOF: Final = "no such proof on this request"
MISSING: Final = "the proof's file is missing: ask the person to send it again"
DAMAGED: Final = "the proof's file is damaged: ask the person to send it again"


@router.get("", response_model=PaymentListResponse)
async def payments(
    request: Request,
    response: Response,
    view: PaymentView = "waiting",
    q: Annotated[str, Query(max_length=MAX_SEARCH_CHARS)] = "",
    before: uuid.UUID | None = None,
) -> PaymentListResponse:
    response.headers.update(NO_STORE)
    setup = state_of(request).payments
    query = PaymentQuery(view, q, before)
    async with state_of(request).engine.begin() as connection:
        page = await list_payments(connection, query, datetime.now(UTC), setup.starts_on)
    return PaymentListResponse(
        items=[item_response(item) for item in page.items],
        next=page.next,
        pay_to=None if setup.account is None else setup.account.shown(),
    )


@router.get("/{request_id}/proofs/{proof_id}", response_model=None)
async def proof(request: Request, request_id: uuid.UUID, proof_id: uuid.UUID) -> Response:
    """Sent as a receipt is: an image opens in the page, a PDF only downloads."""
    state = state_of(request)
    async with state.engine.begin() as connection:
        try:
            opened = await open_proof(connection, request_id, proof_id, proof_keeper(state))
        except FileNotFoundError:
            raise HTTPException(status_code=NOT_FOUND, detail=MISSING) from None
        except DamagedFileError:
            raise HTTPException(status_code=GONE, detail=DAMAGED) from None
    if opened is None:
        raise HTTPException(status_code=NOT_FOUND, detail=NO_SUCH_PROOF)
    disposition = "inline" if opened.media_type.startswith("image/") else "attachment"
    name = f"bukti-{proof_id}.{EXTENSIONS.get(opened.media_type, 'bin')}"
    headers = {**SAFE_FILE_HEADERS, "Content-Disposition": f'{disposition}; filename="{name}"'}
    return Response(opened.content, media_type=opened.media_type, headers=headers)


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
    async with state_of(request).engine.begin() as connection:
        decision = await reject(connection, request_id, body.reason, datetime.now(UTC))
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
    )
