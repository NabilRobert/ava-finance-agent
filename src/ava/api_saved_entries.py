"""Ava's routes for an entry already saved (D32): changing it and deleting it.

PATCH  /v1/entries/{entry_id}  change a saved entry
DELETE /v1/entries/{entry_id}  delete it and its receipts
"""

import asyncio
import uuid
from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from ava.api_shared import CallerKey, refusal_of, require_caller, state_of
from ava.entry_changes import EntryChanges, EntryProblemError, change_entry, delete_entry
from ava.gates import Admission
from ava.metadata.vocabulary import EntryDirection
from ava.owners import owner_of
from ava.parsing.amount import MAX_ENTRY_RUPIAH

ENTRY_PROBLEM_STATUS = {"entry_not_found": 404, "unknown_category": 422, "amount_out_of_range": 422}

router = APIRouter()


class EntryChangeBody(BaseModel):
    user_id: uuid.UUID
    business_id: uuid.UUID | None = None
    transaction_name: str | None = Field(default=None, min_length=1, max_length=200)
    amount_minor: int | None = Field(default=None, gt=0, le=MAX_ENTRY_RUPIAH)
    occurred_on: date | None = None
    direction: EntryDirection | None = None
    category: str | None = Field(default=None, min_length=1, max_length=40)
    remember_category: bool = False


def _entry_problem(problem: EntryProblemError) -> JSONResponse:
    status = ENTRY_PROBLEM_STATUS[problem.status]
    return JSONResponse({"status": problem.status}, status_code=status)


@router.patch("/v1/entries/{entry_id}", response_model=None)
async def change_saved(
    request: Request, entry_id: uuid.UUID, body: EntryChangeBody, caller_key: CallerKey = None
) -> dict[str, Any] | JSONResponse:
    state = state_of(request)
    require_caller(state, caller_key)
    admission = Admission(caller_key, None, body.user_id, body.business_id)
    changes = EntryChanges(
        body.transaction_name,
        body.amount_minor,
        body.occurred_on,
        body.direction,
        body.category,
        body.remember_category,
    )
    async with state.engine.begin() as connection:
        refusal = await refusal_of(connection, admission)
        if refusal is not None:
            return refusal
        try:
            changed = await change_entry(connection, owner_of(admission), entry_id, changes)
        except EntryProblemError as problem:
            return _entry_problem(problem)
    return {"status": "changed", "entry": changed}


@router.delete("/v1/entries/{entry_id}", response_model=None)
async def delete_saved(
    request: Request,
    entry_id: uuid.UUID,
    user_id: Annotated[uuid.UUID, Query()],
    business_id: Annotated[uuid.UUID | None, Query()] = None,
    caller_key: CallerKey = None,
) -> dict[str, str] | JSONResponse:
    state = state_of(request)
    require_caller(state, caller_key)
    admission = Admission(caller_key, None, user_id, business_id)
    async with state.engine.begin() as connection:
        refusal = await refusal_of(connection, admission)
        if refusal is not None:
            return refusal
        try:
            removed_files = await delete_entry(connection, owner_of(admission), entry_id)
        except EntryProblemError as problem:
            return _entry_problem(problem)
    # Only after the commit: a rolled-back delete must still find its files.
    for attachment_id in removed_files:
        await asyncio.to_thread(state.files.delete, attachment_id)
    return {"status": "deleted"}
