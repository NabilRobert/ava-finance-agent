"""Ava's routes for an entry already saved (D32): changing it and deleting it.

PATCH  /v1/entries/{entry_id}  change a saved entry
DELETE /v1/entries/{entry_id}  delete it and its receipts
POST   /v1/entries/{entry_id}/loan-preview  what either would do to the loan it pays (D162)
"""

import asyncio
import uuid
from typing import Annotated

from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse

from ava.api.ledger_models import DeletedResponse, EntryChangedResponse, LoanPreviewResponse
from ava.api.shared import CallerKey, plans_start_of, refusal_of, state_of
from ava.entries.changes import EntryChanges, EntryProblemError, change_entry, delete_entry
from ava.entries.payment_preview import preview_loan
from ava.request.gates import Admission
from ava.request.owners import owner_of
from ava.request.request_fields import EntryChangeFields

ENTRY_PROBLEM_STATUS = {
    "entry_not_found": 404,
    "unknown_category": 422,
    "amount_out_of_range": 422,
}

router = APIRouter()


class EntryChangeBody(EntryChangeFields):
    user_id: uuid.UUID

    def as_changes(self) -> EntryChanges:
        return EntryChanges(
            self.transaction_name,
            self.amount_minor,
            self.occurred_on,
            self.direction,
            self.category,
            self.remember_category,
            self.occurred_time,
        )


class LoanPreviewBody(EntryChangeBody):
    """The change about to be saved, as the PATCH takes it."""

    deletes_entry: bool = False  # the entry is about to be deleted: the other fields don't count


def _entry_problem(problem: EntryProblemError) -> JSONResponse:
    status = ENTRY_PROBLEM_STATUS[problem.status]
    return JSONResponse({"status": problem.status}, status_code=status)


@router.patch("/v1/entries/{entry_id}", response_model=EntryChangedResponse)
async def change_saved(
    request: Request, entry_id: uuid.UUID, body: EntryChangeBody, caller_key: CallerKey = None
) -> EntryChangedResponse | JSONResponse:
    state = state_of(request)
    admission = Admission(caller_key, None, body.user_id, body.business_id)
    async with state.engine.begin() as connection:
        refusal = await refusal_of(
            connection, admission, "correct", starts_on=plans_start_of(request)
        )
        if refusal is not None:
            return refusal
        try:
            changed = await change_entry(
                connection, owner_of(admission), entry_id, body.as_changes()
            )
        except EntryProblemError as problem:
            return _entry_problem(problem)
    return EntryChangedResponse(entry=changed)


@router.post("/v1/entries/{entry_id}/loan-preview", response_model=LoanPreviewResponse)
async def preview_saved(
    request: Request, entry_id: uuid.UUID, body: LoanPreviewBody, caller_key: CallerKey = None
) -> LoanPreviewResponse | JSONResponse:
    admission = Admission(caller_key, None, body.user_id, body.business_id)
    changes = None if body.deletes_entry else body.as_changes()
    async with state_of(request).engine.begin() as connection:
        refusal = await refusal_of(
            connection, admission, "correct", starts_on=plans_start_of(request)
        )
        if refusal is not None:
            return refusal
        try:
            loan = await preview_loan(connection, owner_of(admission), entry_id, changes)
        except EntryProblemError as problem:
            return _entry_problem(problem)
    return LoanPreviewResponse(loan=loan)


@router.delete("/v1/entries/{entry_id}", response_model=DeletedResponse)
async def delete_saved(
    request: Request,
    entry_id: uuid.UUID,
    user_id: Annotated[uuid.UUID, Query()],
    business_id: Annotated[uuid.UUID | None, Query()] = None,
    caller_key: CallerKey = None,
) -> DeletedResponse | JSONResponse:
    state = state_of(request)
    admission = Admission(caller_key, None, user_id, business_id)
    async with state.engine.begin() as connection:
        refusal = await refusal_of(
            connection, admission, "correct", starts_on=plans_start_of(request)
        )
        if refusal is not None:
            return refusal
        try:
            removed_files = await delete_entry(connection, owner_of(admission), entry_id)
        except EntryProblemError as problem:
            return _entry_problem(problem)
    # Only after the commit: a rolled-back delete must still find its files.
    for attachment_id in removed_files:
        await asyncio.to_thread(state.files.delete_after_commit, attachment_id)
    return DeletedResponse()
