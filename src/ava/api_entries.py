"""Ava's entry routes (D20): a message becomes a draft, and the person's ✅ saves it.

GET    /v1/entries                            an owner's entries, newest first, with totals
GET    /v1/entries/monthly                    sums per month, for the web's chart
POST   /v1/entries/drafts                     read a message into a draft
POST   /v1/entries/drafts/form                the web form's entry, as a draft
POST   /v1/entries/drafts/{draft_id}/confirm  save it, with any corrections
DELETE /v1/entries/drafts/{draft_id}          the person turned it down
PATCH  /v1/entries/{entry_id}                 change a saved entry (D32)
DELETE /v1/entries/{entry_id}                 delete it and its receipts
"""

import asyncio
import uuid
from datetime import date
from typing import Annotated, Any, Self

from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, model_validator
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.api_chat import gone_draft, keep_draft_exchange, record_saved_draft
from ava.api_shared import (
    AvaState,
    CallerKey,
    IdempotencyKey,
    refusal_of,
    require_caller,
    result_response,
    state_of,
)
from ava.categories import Categorising
from ava.chat import Thread, mark_draft
from ava.confirm import ConfirmRequest, Corrections, confirm_draft, discard_draft
from ava.content.chat_tables import ChatChannel, DraftOutcome
from ava.drafts import DraftRequest, FormDraftRequest, draft_entry, draft_from_form
from ava.entries import EntryQuery, EntrySearch, find_entries, monthly_totals
from ava.entry_changes import EntryChanges, EntryProblemError, change_entry, delete_entry
from ava.gates import Admission
from ava.metadata.vocabulary import EntryDirection
from ava.owners import owner_of, owner_today
from ava.parsing.amount import MAX_ENTRY_RUPIAH, MAX_ENTRY_YEN, Currency
from ava.receipts import receipts_for

MAX_MESSAGE_CHARS = 4096  # Telegram's limit on one text message
# A confirm that can't go ahead, as HTTP.
CONFIRM_PROBLEM_STATUS = {"draft_not_found": 404, "choose_amount": 409, "amount_out_of_range": 422}
ENTRY_PROBLEM_STATUS = {"entry_not_found": 404, "unknown_category": 422, "amount_out_of_range": 422}
MAX_LISTED_ENTRIES = 200  # one page of the web's list
MONTHS_PER_YEAR = 12

router = APIRouter()


def first_of_month_back(today: date, months: int) -> date:
    """The first day of the month `months - 1` before today's: 12 months ends this month."""
    month_index = today.year * MONTHS_PER_YEAR + today.month - 1 - (months - 1)
    return date(month_index // MONTHS_PER_YEAR, month_index % MONTHS_PER_YEAR + 1, 1)


class DraftBody(BaseModel):
    user_id: uuid.UUID
    business_id: uuid.UUID | None = None
    text: str = Field(min_length=1, max_length=MAX_MESSAGE_CHARS)
    channel: ChatChannel | None = None  # where it was written; None: not in the Ask thread


class EntryFilter(BaseModel):
    user_id: uuid.UUID
    business_id: uuid.UUID | None = None
    date_from: date | None = None
    date_to: date | None = None
    direction: EntryDirection | None = None


class FormDraftBody(BaseModel):
    user_id: uuid.UUID
    business_id: uuid.UUID | None = None
    transaction_name: str = Field(min_length=1, max_length=200)
    amount_minor: int = Field(gt=0, le=MAX_ENTRY_RUPIAH)
    direction: EntryDirection = EntryDirection.SPENDING
    occurred_on: date
    currency: Currency | None = None  # None: the person's home currency (D39)

    @model_validator(mode="after")
    def yen_fits_its_ledger_and_limit(self) -> Self:
        if self.currency is not Currency.JPY:
            return self
        if self.business_id is not None:
            raise ValueError("yen is kept in a person's own notes only, not a business's (D39)")
        if self.amount_minor > MAX_ENTRY_YEN:
            raise ValueError(f"a yen entry is at most ¥{MAX_ENTRY_YEN:,}")
        return self


class ConfirmBody(BaseModel):
    user_id: uuid.UUID
    business_id: uuid.UUID | None = None
    amount_minor: int | None = None
    category: str | None = Field(default=None, min_length=1, max_length=40)
    transaction_name: str | None = Field(default=None, min_length=1, max_length=200)
    occurred_on: date | None = None


class EntryChangeBody(BaseModel):
    user_id: uuid.UUID
    business_id: uuid.UUID | None = None
    transaction_name: str | None = Field(default=None, min_length=1, max_length=200)
    amount_minor: int | None = Field(default=None, gt=0, le=MAX_ENTRY_RUPIAH)
    occurred_on: date | None = None
    direction: EntryDirection | None = None
    category: str | None = Field(default=None, min_length=1, max_length=40)
    remember_category: bool = False


def categorising_of(state: AvaState) -> Categorising:
    services = state.services
    return Categorising(services.categoriser, services.spend_cap_usd, services.limits)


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
    result = await draft_entry(
        state.engine, draft_request, state.keys.caller_key, categorising_of(state)
    )
    thread = Thread(body.user_id, body.business_id)
    await keep_draft_exchange(state, thread, body.channel, body.text, result)
    return result_response(result)


@router.get("/v1/entries", response_model=None)
async def list_entries(
    request: Request, entry_filter: Annotated[EntryFilter, Query()], caller_key: CallerKey = None
) -> dict[str, Any] | JSONResponse:
    state = state_of(request)
    require_caller(state, caller_key)
    admission = Admission(caller_key, None, entry_filter.user_id, entry_filter.business_id)
    query = EntryQuery(
        date_from=entry_filter.date_from,
        date_to=entry_filter.date_to,
        direction=entry_filter.direction,
    )
    async with state.engine.connect() as connection:
        refusal = await refusal_of(connection, admission)
        if refusal is not None:
            return refusal
        found = await find_entries(connection, owner_of(admission), query, MAX_LISTED_ENTRIES)
        return await _with_receipts(connection, admission, found)


async def _with_receipts(
    connection: AsyncConnection, admission: Admission, found: EntrySearch
) -> dict[str, Any]:
    """The list as the model's tool sees it, plus each entry's receipts, for the web only."""
    entry_ids = [uuid.UUID(str(row["entry_id"])) for row in found.rows]
    receipts = await receipts_for(connection, owner_of(admission), entry_ids)
    entries = [
        {**row, "entry_id": str(entry_id), "receipts": receipts.get(entry_id, [])}
        for row, entry_id in zip(found.rows, entry_ids, strict=True)
    ]
    return {**found.as_tool_result(), "entries": entries}


@router.get("/v1/entries/monthly", response_model=None)
async def entries_by_month(
    request: Request,
    user_id: Annotated[uuid.UUID, Query()],
    business_id: Annotated[uuid.UUID | None, Query()] = None,
    months: Annotated[int, Query(ge=1, le=24)] = 12,
    caller_key: CallerKey = None,
) -> dict[str, Any] | JSONResponse:
    state = state_of(request)
    require_caller(state, caller_key)
    admission = Admission(caller_key, None, user_id, business_id)
    async with state.engine.connect() as connection:
        refusal = await refusal_of(connection, admission)
        if refusal is not None:
            return refusal
        since = first_of_month_back(await owner_today(connection, user_id), months)
        totals = await monthly_totals(connection, owner_of(admission), since)
    return {"since": since.isoformat(), "months": totals}


@router.post("/v1/entries/drafts/form")
async def draft_from_web_form(
    request: Request,
    body: FormDraftBody,
    caller_key: CallerKey = None,
    idempotency_key: IdempotencyKey = None,
) -> JSONResponse:
    state = state_of(request)
    admission = Admission(caller_key, idempotency_key, body.user_id, body.business_id)
    form = FormDraftRequest(
        admission,
        body.transaction_name,
        body.amount_minor,
        body.direction,
        body.occurred_on,
        body.currency,
    )
    result = await draft_from_form(
        state.engine, form, state.keys.caller_key, categorising_of(state)
    )
    return result_response(result)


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
    corrections = Corrections(
        body.amount_minor, body.transaction_name, body.occurred_on, body.category
    )
    confirm_request = ConfirmRequest(admission, draft_id, corrections)
    result = await confirm_draft(state.engine, confirm_request, state.keys.caller_key)
    thread = Thread(body.user_id, body.business_id)
    await record_saved_draft(state, thread, draft_id, result)
    if result.get("status") == "draft_not_found":
        result = {**result, **await gone_draft(state, thread, draft_id)}
    problem = CONFIRM_PROBLEM_STATUS.get(str(result.get("status")))
    return JSONResponse(result, status_code=problem) if problem else result_response(result)


@router.delete("/v1/entries/drafts/{draft_id}", response_model=None)
async def discard(
    request: Request,
    draft_id: uuid.UUID,
    user_id: Annotated[uuid.UUID, Query()],
    business_id: Annotated[uuid.UUID | None, Query()] = None,
    caller_key: CallerKey = None,
) -> dict[str, str] | JSONResponse:
    state = state_of(request)
    require_caller(state, caller_key)
    admission = Admission(caller_key, None, user_id, business_id)
    async with state.engine.begin() as connection:
        is_discarded = await discard_draft(connection, admission, draft_id)
        if is_discarded:
            await mark_draft(connection, user_id, draft_id, DraftOutcome.DISCARDED)
    if not is_discarded:
        gone = await gone_draft(state, Thread(user_id, business_id), draft_id)
        return JSONResponse({**gone, "detail": "no such draft of this person's"}, status_code=404)
    return {"status": "discarded"}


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
