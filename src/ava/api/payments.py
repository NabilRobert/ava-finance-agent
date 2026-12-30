"""Paying for a plan, for the person (D132 to D134). The work is in ava/payments/.

GET    /v1/people/{user_id}/plan-request             their newest request, where to pay, and
                                                     the lengths they can sign up for
POST   /v1/people/{user_id}/plan-request             sign up: a plan and its months
DELETE /v1/people/{user_id}/plan-request             cancel, until it is approved
POST   /v1/people/{user_id}/plan-request/proofs      the photo or PDF of the transfer; the admin
                                                     hears of it after the answer (D141)
POST   /v1/people/{user_id}/plan-request/activation  the code, or the button (null)

While plans are off every one of them answers 404, so paying doesn't exist yet. A frozen
person can look and cancel, not sign up, pay or switch on (D102). What a request's state
doesn't allow is a 409 with its reason (api/problems.py). An answer that can hold the bank
details is never cached.
"""

import uuid
from datetime import UTC, datetime
from typing import Annotated, Final

from fastapi import APIRouter, BackgroundTasks, File, HTTPException, Request, Response, UploadFile
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.api.payments_models import (
    ActivationBody,
    ActivationResponse,
    MyPlanRequestResponse,
    PlanRequestResponse,
    SignUpBody,
    choice_response,
    request_response,
)
from ava.api.shared import (
    SERVICE_UNAVAILABLE,
    AvaState,
    CallerKey,
    plans_start_of,
    refusal_of,
    refused_read,
    state_of,
)
from ava.entries.files import MAX_FILE_BYTES, FileRefusedError
from ava.metadata.vocabulary import RefusalReason
from ava.payments.activation import CODE_LIMIT, activate
from ava.payments.choices import choices_for
from ava.payments.contact_number import contact_number_of
from ava.payments.proof_alert import tell_admin
from ava.payments.proof_files import proof_store
from ava.payments.proofs import ProofKeeper, add_proof
from ava.payments.requests import (
    cancel,
    has_email,
    has_username,
    newest_request,
    settle_started,
    sign_up,
)
from ava.payments.vocabulary import RequestState
from ava.plans.plan_on import plans_are_on
from ava.request.gates import Admission, RefusedError, Use
from ava.request.owners import owner_today
from ava.whatsapp.notices import has_telegram

router = APIRouter(prefix="/v1/people/{user_id}/plan-request")
CREATED: Final = 201
NOT_FOUND: Final = 404
NO_STORE: Final = {"Cache-Control": "private, no-store"}
STORE_FAILED: Final = "the file couldn't be saved on the server: try again in a while"
# The states a person still has to transfer in, or transfer again.
TO_BE_PAID: Final = (RequestState.WAITING_PAYMENT, RequestState.REJECTED)


def proof_keeper(state: AvaState) -> ProofKeeper:
    return ProofKeeper(
        proof_store(state.files), state.keys.master_key, state.payments.admin_telegram_id
    )


async def require_plans_on(
    request: Request, connection: AsyncConnection, user_id: uuid.UUID
) -> None:
    """A 404 while plans are off on the person's day: paying doesn't exist yet."""
    starts_on = state_of(request).payments.starts_on
    if not plans_are_on(starts_on, await owner_today(connection, user_id)):
        raise HTTPException(status_code=NOT_FOUND)


async def _refusal(
    request: Request, connection: AsyncConnection, admission: Admission, use: Use
) -> JSONResponse | None:
    """A 404 while plans are off on the person's day; then the gates every route has. Name
    `use=` at each call: the Freeze sweep reads it there."""
    await require_plans_on(request, connection, admission.user_id)
    return await refusal_of(connection, admission, use, starts_on=plans_start_of(request))


@router.get("", response_model=MyPlanRequestResponse)
async def my_request(
    request: Request, response: Response, user_id: uuid.UUID, caller_key: CallerKey = None
) -> MyPlanRequestResponse | JSONResponse:
    response.headers.update(NO_STORE)
    account, starts_on = state_of(request).payments.account, state_of(request).payments.starts_on
    now = datetime.now(UTC)
    async with state_of(request).engine.begin() as connection:
        refusal = await _refusal(
            request, connection, Admission(caller_key, None, user_id, None), use="read"
        )
        if refusal is not None:
            return refusal
        await settle_started(connection, now, user_id)
        newest = await newest_request(connection, user_id)
        is_email_set = await has_email(connection, user_id)
        is_username_set = await has_username(connection, user_id)
        is_on_telegram = await has_telegram(connection, user_id)
        contact = await contact_number_of(connection, user_id, now, starts_on)
        choices = await choices_for(connection, user_id, now, starts_on)
    is_to_be_paid = newest is not None and newest.state in TO_BE_PAID
    return MyPlanRequestResponse(
        request=None if newest is None else request_response(newest),
        has_email=is_email_set,
        has_username=is_username_set,
        has_telegram=is_on_telegram,
        contact_number=contact.number,
        suggested_number=contact.suggestion,
        can_remove_number=contact.can_remove,
        operator_name=state_of(request).operator.name,
        operator_contact=state_of(request).operator.contact,
        can_pay=account is not None,
        pay_to=account.shown() if account is not None and is_to_be_paid else None,
        choices=[choice_response(choice) for choice in choices],
    )


@router.post("", status_code=CREATED, response_model=PlanRequestResponse)
async def sign_up_for_plan(
    request: Request, user_id: uuid.UUID, body: SignUpBody, caller_key: CallerKey = None
) -> PlanRequestResponse | JSONResponse:
    can_pay = state_of(request).payments.account is not None
    async with state_of(request).engine.begin() as connection:
        refusal = await _refusal(
            request, connection, Admission(caller_key, None, user_id, None), use="pay"
        )
        if refusal is not None:
            return refusal
        choice = (body.plan, body.months)
        try:
            opened = await sign_up(connection, user_id, choice, datetime.now(UTC), can_pay)
        except RefusedError as refused:  # too many sign-ups today
            return refused_read(refused)
    return request_response(opened)


@router.delete("", response_model=PlanRequestResponse)
async def cancel_request(
    request: Request, user_id: uuid.UUID, caller_key: CallerKey = None
) -> PlanRequestResponse | JSONResponse:
    async with state_of(request).engine.begin() as connection:
        refusal = await _refusal(
            request, connection, Admission(caller_key, None, user_id, None), use="correct"
        )
        if refusal is not None:
            return refusal
        cancelled = await cancel(connection, user_id, datetime.now(UTC))
    return request_response(cancelled)


@router.post("/proofs", response_model=PlanRequestResponse)
async def send_proof(
    request: Request,
    user_id: uuid.UUID,
    file: Annotated[UploadFile, File()],
    background: BackgroundTasks,
    caller_key: CallerKey = None,
) -> PlanRequestResponse | JSONResponse:
    state = state_of(request)
    admission = Admission(caller_key, None, user_id, None)
    async with state.engine.connect() as connection:
        refusal = await _refusal(request, connection, admission, use="pay")
    if refusal is not None:
        return refusal
    # One byte past the limit, so an oversized upload is refused without reading it all.
    sent = await file.read(MAX_FILE_BYTES + 1)
    try:
        added = await add_proof(
            state.engine, admission, sent, proof_keeper(state), datetime.now(UTC)
        )
    except FileRefusedError as refused:
        return refused_read(RefusedError(refused.reason))
    except RefusedError as refused:  # the disk is short of space
        return refused_read(refused)
    except OSError:
        raise HTTPException(status_code=SERVICE_UNAVAILABLE, detail=STORE_FAILED) from None
    if added.is_new_try:
        alerts = state.payments.alerts
        background.add_task(tell_admin, state.engine, alerts, added.request, state.web_url)
    return request_response(added.request)


@router.post("/activation", response_model=ActivationResponse)
async def activate_plan(
    request: Request, user_id: uuid.UUID, body: ActivationBody, caller_key: CallerKey = None
) -> ActivationResponse | JSONResponse:
    starts_on = state_of(request).payments.starts_on
    async with state_of(request).engine.begin() as connection:
        refusal = await _refusal(
            request, connection, Admission(caller_key, None, user_id, None), use="pay"
        )
        if refusal is not None:
            return refusal
        # Every typed code counts, right or wrong, so a guess can't be told from a try.
        if body.code is not None and not CODE_LIMIT.admit(user_id):
            return refused_read(RefusedError(RefusalReason.RATE_LIMITED))
        done = await activate(connection, user_id, body.code, datetime.now(UTC), starts_on)
    return ActivationResponse(status=done.status, active_until=done.active_until)
