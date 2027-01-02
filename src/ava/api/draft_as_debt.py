"""POST /v1/entries/drafts/{draft_id}/as-debt: a payment's draft becomes a new debt's (D162)."""

import uuid

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from ava.api.draft_models import DraftProblemResponse
from ava.api.holding_models import HoldingDraftReadResponse
from ava.api.shared import (
    CallerKey,
    IdempotencyKey,
    plans_start_of,
    result_response,
    state_of,
)
from ava.entries.draft_as_debt import draft_as_debt
from ava.entries.draft_changes import DraftChangeError
from ava.request.gates import Admission

NOT_FOUND = 404

router = APIRouter()


class AsDebtBody(BaseModel):
    user_id: uuid.UUID


@router.post("/v1/entries/drafts/{draft_id}/as-debt", response_model=HoldingDraftReadResponse)
async def as_debt(
    request: Request,
    draft_id: uuid.UUID,
    body: AsDebtBody,
    caller_key: CallerKey = None,
    idempotency_key: IdempotencyKey = None,
) -> JSONResponse:
    state = state_of(request)
    try:
        answer = await draft_as_debt(
            state.engine,
            Admission(caller_key, idempotency_key, body.user_id, None),
            draft_id,
            state.keys.caller_key,
            starts_on=plans_start_of(request),
        )
    except DraftChangeError as problem:  # the only one a swap meets: the draft is gone
        refused = DraftProblemResponse(status=problem.status)
        return JSONResponse(refused.model_dump(mode="json", exclude_unset=True), NOT_FOUND)
    return result_response(answer)
