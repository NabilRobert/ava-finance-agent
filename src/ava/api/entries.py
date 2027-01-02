"""Ava's entry routes (D20): a message becomes a draft, and the person's ✅ saves it.

GET    /v1/entries                            an owner's entries, newest first, with totals
GET    /v1/entries/monthly                    sums per month, for the web's chart
POST   /v1/entries/drafts                     read a message into a draft
POST   /v1/entries/drafts/form                the web form's entry, as a draft
POST   /v1/entries/drafts/{draft_id}/confirm  save it, with any corrections
PATCH  /v1/entries/drafts/{draft_id}          change it before saving; it comes back to confirm
DELETE /v1/entries/drafts/{draft_id}          the person turned it down

Changing and deleting a saved entry are in api/saved_entries.py.
"""

import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.api.chat import gone_draft, keep_draft_exchange, record_saved_draft
from ava.api.draft_models import (
    ConfirmAnswer,
    DiscardedResponse,
    DraftAnswer,
    DraftProblemResponse,
    EntriesResponse,
    GoneDraftResponse,
    MonthlyResponse,
    ShownDraftResponse,
)
from ava.api.draft_notes import with_notes
from ava.api.shared import (
    AvaState,
    CallerKey,
    IdempotencyKey,
    plans_start_of,
    refusal_of,
    result_response,
    state_of,
)
from ava.ask.chat import Thread, mark_draft
from ava.content.chat_tables import ChatChannel, DraftOutcome
from ava.entries.categories import Categorising
from ava.entries.chat_tip_kinds import OfferedTips
from ava.entries.confirm import ConfirmRequest, Corrections, confirm_draft, discard_draft
from ava.entries.draft_changes import DraftChangeError, change_draft
from ava.entries.draft_row import DraftChange
from ava.entries.drafts import DraftRequest, FormDraftRequest, draft_entry, draft_from_form
from ava.entries.receipts import receipts_for
from ava.entries.search import EntryQuery, EntrySearch, find_entries, monthly_totals
from ava.parsing.home_currency import MAX_ENTRY_BY_CURRENCY
from ava.request.gates import Admission
from ava.request.owners import owner_home_currency, owner_of, owner_today
from ava.request.request_fields import (
    ConfirmFields,
    DraftChangeFields,
    EntryFilterFields,
    EntryFormFields,
    MessageFields,
)

# A confirm that can't go ahead, as HTTP.
CONFIRM_PROBLEM_STATUS = {
    "draft_not_found": 404,
    "choose_amount": 409,
    "choose_loan": 409,
    "amount_out_of_range": 422,
}
CHANGE_PROBLEM_STATUS = {"draft_not_found": 404}  # the rest are refused values: 422
UNPROCESSABLE = 422
MAX_LISTED_ENTRIES = 200  # one page of the web's list
MONTHS_PER_YEAR = 12

router = APIRouter()


def first_of_month_back(today: date, months: int) -> date:
    """The first day of the month `months - 1` before today's: 12 months ends this month."""
    month_index = today.year * MONTHS_PER_YEAR + today.month - 1 - (months - 1)
    return date(month_index // MONTHS_PER_YEAR, month_index % MONTHS_PER_YEAR + 1, 1)


class DraftBody(MessageFields):
    user_id: uuid.UUID
    channel: ChatChannel | None = None  # where it was written; None: not in the Ask thread
    # A photo came with the message and the front end keeps it until a bare amount is named.
    has_photo: bool = False


class EntryFilter(EntryFilterFields):
    user_id: uuid.UUID


class FormDraftBody(EntryFormFields):
    user_id: uuid.UUID


class ConfirmBody(ConfirmFields):
    user_id: uuid.UUID
    tips: OfferedTips = ()  # what the chat can show under the save (D152)


class DraftChangeBody(DraftChangeFields):
    user_id: uuid.UUID


def categorising_of(state: AvaState) -> Categorising:
    services = state.services
    return Categorising(
        services.categoriser,
        services.monthly_budget_usd,
        services.limits,
        services.plans_start_on,
    )


@router.post("/v1/entries/drafts", response_model=DraftAnswer)
async def draft_from_message(
    request: Request,
    body: DraftBody,
    caller_key: CallerKey = None,
    idempotency_key: IdempotencyKey = None,
) -> JSONResponse:
    state = state_of(request)
    admission = Admission(caller_key, idempotency_key, body.user_id, body.business_id)
    draft_request = DraftRequest(
        admission, body.text, body.direction, body.channel, has_photo=body.has_photo
    )
    result = await draft_entry(
        state.engine,
        draft_request,
        state.keys.caller_key,
        categorising_of(state),
        starts_on=plans_start_of(request),
    )
    thread = Thread(body.user_id, body.business_id)
    await keep_draft_exchange(state, thread, body.channel, body.text, result)
    return result_response(await with_notes(state, body.user_id, body.text, result))


@router.get("/v1/entries", response_model=EntriesResponse)
async def list_entries(
    request: Request, entry_filter: Annotated[EntryFilter, Query()], caller_key: CallerKey = None
) -> EntriesResponse | JSONResponse:
    state = state_of(request)
    admission = Admission(caller_key, None, entry_filter.user_id, entry_filter.business_id)
    query = EntryQuery(
        date_from=entry_filter.date_from,
        date_to=entry_filter.date_to,
        direction=entry_filter.direction,
    )
    async with state.engine.connect() as connection:
        refusal = await refusal_of(connection, admission, "read", starts_on=plans_start_of(request))
        if refusal is not None:
            return refusal
        found = await find_entries(connection, owner_of(admission), query, MAX_LISTED_ENTRIES)
        return await _with_receipts(connection, admission, found)


async def _with_receipts(
    connection: AsyncConnection, admission: Admission, found: EntrySearch
) -> EntriesResponse:
    """The entries and their totals, plus each entry's receipts, for the web only."""
    entry_ids = [uuid.UUID(str(row["entry_id"])) for row in found.rows]
    receipts = await receipts_for(connection, owner_of(admission), entry_ids)
    entries = [
        {**row, "entry_id": str(entry_id), "receipts": receipts.get(entry_id, [])}
        for row, entry_id in zip(found.rows, entry_ids, strict=True)
    ]
    # The rows hold dates, times and ids as the database gives them: encoded as FastAPI
    # always encoded this answer, so each keeps its wire form ("+00:00", not Pydantic's "Z").
    listing = jsonable_encoder(
        {"entries": entries, "totals_minor_units": found.totals, "is_truncated": found.is_truncated}
    )
    return EntriesResponse.model_validate(listing)


@router.get("/v1/entries/monthly", response_model=MonthlyResponse)
async def entries_by_month(
    request: Request,
    user_id: Annotated[uuid.UUID, Query()],
    business_id: Annotated[uuid.UUID | None, Query()] = None,
    months: Annotated[int, Query(ge=1, le=24)] = 12,
    caller_key: CallerKey = None,
) -> MonthlyResponse | JSONResponse:
    state = state_of(request)
    admission = Admission(caller_key, None, user_id, business_id)
    async with state.engine.connect() as connection:
        refusal = await refusal_of(connection, admission, "read", starts_on=plans_start_of(request))
        if refusal is not None:
            return refusal
        since = first_of_month_back(await owner_today(connection, user_id), months)
        totals = await monthly_totals(connection, owner_of(admission), since)
    return MonthlyResponse.model_validate({"since": since.isoformat(), "months": totals})


@router.post("/v1/entries/drafts/form", response_model=DraftAnswer)
async def draft_from_web_form(
    request: Request,
    body: FormDraftBody,
    caller_key: CallerKey = None,
    idempotency_key: IdempotencyKey = None,
) -> JSONResponse:
    state = state_of(request)
    admission = Admission(caller_key, idempotency_key, body.user_id, body.business_id)
    currency = body.currency
    if currency is None:  # the person's home currency (D39), whose limit applies
        async with state.engine.connect() as connection:
            currency = await owner_home_currency(connection, admission)
    if body.amount_minor > MAX_ENTRY_BY_CURRENCY[currency]:
        # The same answer a confirm gives, before a draft is made that could never be saved.
        too_big = DraftProblemResponse(status="amount_out_of_range")
        return JSONResponse(too_big.model_dump(mode="json", exclude_unset=True), UNPROCESSABLE)
    form = FormDraftRequest(
        admission,
        body.transaction_name,
        body.amount_minor,
        body.direction,
        body.occurred_on,
        currency,
        body.occurred_time,
    )
    result = await draft_from_form(
        state.engine,
        form,
        state.keys.caller_key,
        categorising_of(state),
        starts_on=plans_start_of(request),
    )
    return result_response(result)


@router.post("/v1/entries/drafts/{draft_id}/confirm", response_model=ConfirmAnswer)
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
        body.amount_minor,
        body.transaction_name,
        body.occurred_on,
        body.category,
        body.occurred_time,
    )
    confirm_request = ConfirmRequest(admission, draft_id, corrections, frozenset(body.tips))
    result = await confirm_draft(
        state.engine, confirm_request, state.keys.caller_key, starts_on=plans_start_of(request)
    )
    thread = Thread(body.user_id, body.business_id)
    await record_saved_draft(state, thread, draft_id, result)
    if result.get("status") == "draft_not_found":
        result = {**result, **await gone_draft(state, thread, draft_id)}
    problem = CONFIRM_PROBLEM_STATUS.get(str(result.get("status")))
    return JSONResponse(result, status_code=problem) if problem else result_response(result)


@router.patch("/v1/entries/drafts/{draft_id}", response_model=ShownDraftResponse)
async def change(
    request: Request, draft_id: uuid.UUID, body: DraftChangeBody, caller_key: CallerKey = None
) -> ShownDraftResponse | JSONResponse:
    """Keeps the change on the draft, unsaved: the draft comes back to be confirmed again."""
    state = state_of(request)
    admission = Admission(caller_key, None, body.user_id, body.business_id)
    change = DraftChange(
        body.transaction_name,
        body.amount_minor,
        body.category,
        body.occurred_on,
        body.occurred_time,
        body.direction,
        body.loan_id,
        body.loan_amount_minor,
        body.leaves_loan_alone,
    )
    try:
        async with state.engine.begin() as connection:
            # The gates as for a new draft: nothing changes for someone waiting to be
            # deleted, or in a business being deleted (G3, G4).
            refusal = await refusal_of(
                connection, admission, "record", starts_on=plans_start_of(request)
            )
            if refusal is not None:
                return refusal
            shown = await change_draft(connection, admission, draft_id, change)
            return ShownDraftResponse.model_validate(shown)
    except DraftChangeError as problem:
        status_code = CHANGE_PROBLEM_STATUS.get(problem.status, UNPROCESSABLE)
        refused = DraftProblemResponse(status=problem.status)
        return JSONResponse(refused.model_dump(mode="json", exclude_unset=True), status_code)


@router.delete("/v1/entries/drafts/{draft_id}", response_model=DiscardedResponse)
async def discard(
    request: Request,
    draft_id: uuid.UUID,
    user_id: Annotated[uuid.UUID, Query()],
    business_id: Annotated[uuid.UUID | None, Query()] = None,
    caller_key: CallerKey = None,
) -> DiscardedResponse | JSONResponse:
    state = state_of(request)
    admission = Admission(caller_key, None, user_id, business_id)
    async with state.engine.begin() as connection:
        refusal = await refusal_of(
            connection, admission, "correct", starts_on=plans_start_of(request)
        )  # as for changing, above
        if refusal is not None:
            return refusal
        is_discarded = await discard_draft(connection, admission, draft_id)
        if is_discarded:
            await mark_draft(connection, user_id, draft_id, DraftOutcome.DISCARDED)
    if not is_discarded:
        gone = await gone_draft(state, Thread(user_id, business_id), draft_id)
        answer = GoneDraftResponse.model_validate(
            {**gone, "detail": "no such draft of this person's"}
        )
        return JSONResponse(answer.model_dump(mode="json", exclude_unset=True), status_code=404)
    return DiscardedResponse(status="discarded")
