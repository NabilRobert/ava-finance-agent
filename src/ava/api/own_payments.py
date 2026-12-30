"""A person's own payments, for them to look back at (D132). The work is in ava/payments/.

GET /v1/people/{user_id}/plan-payments?before=                              newest first
GET /v1/people/{user_id}/plan-payments/{request_id}/proofs/{proof_id}       a proof they sent

Only for reading, so a frozen person can look (D102). 404 while plans are off, as the rest
of a person's payment routes (api/payments.py). Never the account to pay to.
"""

import uuid
from datetime import UTC, date, datetime

from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from ava.api.payments import NO_STORE, proof_keeper, require_plans_on
from ava.api.proof_answer import proof_answer
from ava.api.shared import CallerKey, plans_start_of, refusal_of, state_of
from ava.payments.admin_filters import PaymentStanding
from ava.payments.own_payments import OwnPayment, own_payments
from ava.payments.vocabulary import RequestState
from ava.plans.catalog import PlanName
from ava.request.gates import Admission

router = APIRouter(prefix="/v1/people/{user_id}/plan-payments")
# The code is a payment's number for people, once an approval has given it one.
NUMBERED = (RequestState.APPROVED, RequestState.ACTIVE)
UNDECIDED = (RequestState.WAITING_PAYMENT, RequestState.PROOF_SENT)


class OwnProofResponse(BaseModel):
    proof_id: uuid.UUID
    media_type: str
    sent_at: datetime


class OwnPaymentResponse(BaseModel):
    """One sign-up of theirs, mirrored in `ava_client/payments.py`."""

    request_id: uuid.UUID
    plan: PlanName
    months: int
    amount_minor: int  # whole rupiah (D39)
    currency: str
    state: RequestState
    standing: PaymentStanding | None  # None unless its state is active
    created_at: datetime
    proof_sent_at: datetime | None  # the first proof; None: none was sent
    decided_at: datetime | None  # approved, rejected, cancelled or undone; None: not yet
    reject_reason: str | None  # None unless rejected
    returned_at: datetime | None  # None: nothing was sent back
    first_day: date | None  # the paid days; None before approval and after an undo
    last_day: date | None
    code: str | None  # None unless approved or active
    proofs: list[OwnProofResponse]  # oldest first
    proofs_removed: bool  # True: some were sent, and are gone since their year is over


class OwnPaymentsResponse(BaseModel):
    items: list[OwnPaymentResponse]
    next: uuid.UUID | None  # send it as `before` for older ones; None at the end


def _shown(payment: OwnPayment) -> OwnPaymentResponse:
    request = payment.request
    is_rejected = request.state == RequestState.REJECTED
    return OwnPaymentResponse(
        request_id=request.request_id,
        plan=request.plan,
        months=request.months,
        amount_minor=request.amount_minor,
        currency=request.currency,
        state=request.state,
        standing=payment.standing,
        created_at=request.created_at,
        proof_sent_at=request.proof_sent_at,
        # A new proof after a rejection waits again; the old decision's date isn't its own.
        decided_at=None if request.state in UNDECIDED else request.decided_at,
        reject_reason=request.reject_reason if is_rejected else None,
        returned_at=request.returned_at,
        first_day=request.first_day,
        last_day=request.last_day,
        code=request.code if request.state in NUMBERED else None,
        proofs=[
            OwnProofResponse(
                proof_id=proof.proof_id, media_type=proof.media_type, sent_at=proof.sent_at
            )
            for proof in payment.proofs
        ],
        proofs_removed=payment.is_proof_removed,
    )


@router.get("", response_model=OwnPaymentsResponse)
async def payments(
    request: Request,
    response: Response,
    user_id: uuid.UUID,
    before: uuid.UUID | None = None,
    caller_key: CallerKey = None,
) -> OwnPaymentsResponse | JSONResponse:
    response.headers.update(NO_STORE)
    async with state_of(request).engine.begin() as connection:
        await require_plans_on(request, connection, user_id)
        refusal = await refusal_of(
            connection,
            Admission(caller_key, None, user_id, None),
            "read",
            starts_on=plans_start_of(request),
        )
        if refusal is not None:
            return refusal
        page = await own_payments(connection, user_id, before, datetime.now(UTC))
    return OwnPaymentsResponse(items=[_shown(item) for item in page.items], next=page.next)


@router.get("/{request_id}/proofs/{proof_id}", response_model=None)
async def own_proof(
    request: Request,
    user_id: uuid.UUID,
    request_id: uuid.UUID,
    proof_id: uuid.UUID,
    caller_key: CallerKey = None,
) -> Response:
    state = state_of(request)
    async with state.engine.begin() as connection:
        await require_plans_on(request, connection, user_id)
        refusal = await refusal_of(
            connection,
            Admission(caller_key, None, user_id, None),
            "read",
            starts_on=plans_start_of(request),
        )
        if refusal is not None:
            return refusal
        return await proof_answer(connection, (request_id, proof_id), proof_keeper(state), user_id)
