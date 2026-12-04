"""Ava's entry routes (D20): a message becomes a draft, and the person's ✅ saves it.

POST   /v1/entries/drafts                     read a message into a draft
POST   /v1/entries/drafts/{draft_id}/confirm  save it, with any corrections
DELETE /v1/entries/drafts/{draft_id}          the person turned it down
"""

import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from ava.api_shared import CallerKey, IdempotencyKey, require_caller, result_response, state_of
from ava.drafts import (
    ConfirmRequest,
    Corrections,
    DraftRequest,
    confirm_draft,
    discard_draft,
    draft_entry,
)
from ava.gates import Admission

MAX_MESSAGE_CHARS = 4096  # Telegram's limit on one text message
# A confirm that can't go ahead, as HTTP.
CONFIRM_PROBLEM_STATUS = {"draft_not_found": 404, "choose_amount": 409, "amount_out_of_range": 422}

router = APIRouter()


class DraftBody(BaseModel):
    user_id: uuid.UUID
    business_id: uuid.UUID | None = None
    text: str = Field(min_length=1, max_length=MAX_MESSAGE_CHARS)


class ConfirmBody(BaseModel):
    user_id: uuid.UUID
    business_id: uuid.UUID | None = None
    amount_minor: int | None = None
    transaction_name: str | None = Field(default=None, min_length=1, max_length=200)
    occurred_on: date | None = None


@router.post("/v1/entries/drafts")
async def draft_from_message(
    request: Request,
    body: DraftBody,
    caller_key: CallerKey = None,
    idempotency_key: IdempotencyKey = None,
) -> JSONResponse:
    state = state_of(request)
    admission = Admission(caller_key, idempotency_key, body.user_id, body.business_id)
    draft_request = DraftRequest(admission, body.text)
    return result_response(await draft_entry(state.engine, draft_request, state.keys.caller_key))


@router.post("/v1/entries/drafts/{draft_id}/confirm")
async def confirm(
    request: Request,
    draft_id: uuid.UUID,
    body: ConfirmBody,
    caller_key: CallerKey = None,
    idempotency_key: IdempotencyKey = None,
) -> JSONResponse:
    state = state_of(request)
    admission = Admission(caller_key, idempotency_key, body.user_id, body.business_id)
    corrections = Corrections(body.amount_minor, body.transaction_name, body.occurred_on)
    confirm_request = ConfirmRequest(admission, draft_id, corrections)
    result = await confirm_draft(state.engine, confirm_request, state.keys.caller_key)
    problem = CONFIRM_PROBLEM_STATUS.get(str(result.get("status")))
    return JSONResponse(result, status_code=problem) if problem else result_response(result)


@router.delete("/v1/entries/drafts/{draft_id}")
async def discard(
    request: Request,
    draft_id: uuid.UUID,
    user_id: Annotated[uuid.UUID, Query()],
    business_id: Annotated[uuid.UUID | None, Query()] = None,
    caller_key: CallerKey = None,
) -> dict[str, str]:
    state = state_of(request)
    require_caller(state, caller_key)
    admission = Admission(caller_key, None, user_id, business_id)
    async with state.engine.begin() as connection:
        if not await discard_draft(connection, admission, draft_id):
            raise HTTPException(status_code=404, detail="no such draft of this person's")
    return {"status": "discarded"}
