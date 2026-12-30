"""The web's holdings over the API (slice A3): the Add form and the drawer.

GET    /v1/people/{user_id}/holdings/{holding_id}                      one holding, its rows
POST   /v1/people/{user_id}/holdings                                   add one (201)
PATCH  /v1/people/{user_id}/holdings/{holding_id}                      change its details
POST   /v1/people/{user_id}/holdings/{holding_id}/amounts              a new dated amount
PATCH  /v1/people/{user_id}/holdings/{holding_id}/amounts/{amount_id}  fix a mistyped row
DELETE /v1/people/{user_id}/holdings/{holding_id}/amounts/{amount_id}  delete a row
POST   /v1/people/{user_id}/holdings/{holding_id}/close                sold or paid off

Each answers with the holding's detail, as the drawer shows it. Every route needs assets
switched on (`assets_off`), and another person's or an unknown id is a 404. Adding a
holding or an amount is a recorded request (src/ava/holdings/saves.py); the rest are edits
(src/ava/holdings/edits.py). A value Yosan won't keep is a 422 naming the reason; both are
answered in api/problems.py.

This router is included after the deletion one, so /holdings/deletion is never read as a
holding id.
"""

import uuid
from collections.abc import Awaitable, Callable
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.api.holding_models import (
    HoldingAmountResponse,
    HoldingDetailResponse,
    RecordedAnswer,
    SavedHoldingResponse,
    WorthLineResponse,
)
from ava.api.shared import (
    CallerKey,
    IdempotencyKey,
    plans_start_of,
    refusal_of,
    refused_read,
    result_response,
    state_of,
)
from ava.holdings.edits import (
    AmountRow,
    HoldingRef,
    NoSuchHoldingError,
    PersonDay,
    amount_rows,
    change_holding,
    close_holding,
    delete_amount,
    fix_amount,
    person_day,
)
from ava.holdings.fields import (
    AmountFixFields,
    CloseFields,
    HoldingChangeFields,
    NewAmountFields,
    NewHoldingFields,
)
from ava.holdings.saves import NewAmountRequest, NewHoldingRequest, add_amount, add_holding
from ava.holdings.worth import worth_on
from ava.holdings.worth_store import is_switched_on, load_holdings, load_price_book
from ava.metadata.vocabulary import Feature, RefusalReason
from ava.request.gates import Admission, RefusedError, Use

router = APIRouter()
CREATED = 201
OK = 200

# One change to a locked holding, given where the person is; the route shows the result.
Edit = Callable[[AsyncConnection, PersonDay], Awaitable[None]]


def _amount_answer(row: AmountRow) -> HoldingAmountResponse:
    edited_at = row.edited_at
    return HoldingAmountResponse(
        amount_id=str(row.amount_id),
        on_day=row.on_day,
        amount_minor=row.amount_minor,
        edited_at=None if edited_at is None else edited_at.isoformat(),
    )


def _changed_on(rows: list[AmountRow], day: PersonDay) -> date | None:
    """The day, where the person is, that its newest row was written or fixed."""
    moments = [row.edited_at or row.created_at for row in rows]
    return max(moments).astimezone(day.zone).date() if moments else None


async def holding_detail(
    connection: AsyncConnection, ref: HoldingRef, day: PersonDay
) -> HoldingDetailResponse:
    """The drawer's holding: its details, its rows newest first, and today's line."""
    found = await load_holdings(connection, ref.user_id, only=ref.holding_id)
    if not found:
        raise NoSuchHoldingError
    holding = found[0]
    book = await load_price_book(connection, {holding.unit}, day.home)
    lines = worth_on([holding], book, day.home, day.today).lines
    rows = await amount_rows(connection, ref)
    is_open = holding.closed_on is None
    return HoldingDetailResponse(
        holding_id=str(holding.holding_id),
        side=holding.side,
        kind=holding.kind,
        custom_kind_id=None if holding.custom_kind_id is None else str(holding.custom_kind_id),
        name=holding.name,
        description=holding.description,
        unit=holding.unit,
        added_on=holding.added_on,
        changed_on=_changed_on(rows, day) or holding.added_on,
        closed_on=holding.closed_on,
        yearly_rate_bps=holding.yearly_rate_bps,
        purchase_price_minor=holding.purchase_price_minor,
        purchase_currency=holding.purchase_currency,
        purchase_on=holding.purchase_on,
        is_liquid_chosen=holding.is_liquid_chosen,
        amounts=[_amount_answer(row) for row in rows],
        line=WorthLineResponse.of(lines[0]) if lines and is_open else None,
    )


async def _edited(
    request: Request, ref: HoldingRef, caller_key: str | None, use: Use, edit: Edit | None = None
) -> HoldingDetailResponse | JSONResponse:
    """The people gates, the assets switch, the edit (if any), then the holding as it reads.
    `use`: "read" to show it, "correct" for an edit, which a Freeze leaves open (D102,
    agreement v8: a frozen person may still correct or delete their data)."""
    async with state_of(request).engine.begin() as connection:
        refusal = await refusal_of(
            connection,
            Admission(caller_key, None, ref.user_id, None),
            use,
            starts_on=plans_start_of(request),
        )
        if refusal is not None:
            return refusal
        if not await is_switched_on(connection, ref.user_id, Feature.ASSETS):
            return refused_read(RefusedError(RefusalReason.ASSETS_OFF))
        day = await person_day(connection, ref.user_id)
        if edit is not None:
            await edit(connection, day)
        return await holding_detail(connection, ref, day)


async def _saved(
    request: Request, admission: Admission, save: Awaitable[RecordedAnswer], status: int
) -> JSONResponse:
    """A recorded save, answered with the holding's detail (a refusal as it came). A repeat
    of the same idempotency key shows the holding as it reads now."""
    saved = await save
    if saved.get("status") != "saved":
        return result_response(saved)
    ref = HoldingRef(admission.user_id, uuid.UUID(str(saved["holding_id"])))
    shown = await _edited(request, ref, admission.caller_key, use="read")  # saved already
    if isinstance(shown, JSONResponse):
        return shown
    answer = SavedHoldingResponse(**shown.model_dump(), request_id=str(saved["request_id"]))
    return JSONResponse(answer.model_dump(mode="json"), status_code=status)


def _holding_path(user_id: uuid.UUID, holding_id: uuid.UUID) -> HoldingRef:
    return HoldingRef(user_id, holding_id)


# The person and the holding, from the path.
Holding = Annotated[HoldingRef, Depends(_holding_path)]
HOLDING = "/v1/people/{user_id}/holdings/{holding_id}"
AMOUNT = f"{HOLDING}/amounts/{{amount_id}}"


@router.get(HOLDING, response_model=HoldingDetailResponse)
async def read_holding(
    request: Request, ref: Holding, caller_key: CallerKey = None
) -> HoldingDetailResponse | JSONResponse:
    return await _edited(request, ref, caller_key, use="read")


@router.post(
    "/v1/people/{user_id}/holdings", response_model=SavedHoldingResponse, status_code=CREATED
)
async def add(
    request: Request,
    user_id: uuid.UUID,
    body: NewHoldingFields,
    caller_key: CallerKey = None,
    idempotency_key: IdempotencyKey = None,
) -> JSONResponse:
    state = state_of(request)
    admission = Admission(caller_key, idempotency_key, user_id, None)
    save = add_holding(
        state.engine,
        NewHoldingRequest(admission, body),
        state.keys.caller_key,
        starts_on=plans_start_of(request),
    )
    return await _saved(request, admission, save, CREATED)


@router.patch(HOLDING, response_model=HoldingDetailResponse)
async def change(
    request: Request, ref: Holding, body: HoldingChangeFields, caller_key: CallerKey = None
) -> HoldingDetailResponse | JSONResponse:
    async def edit(connection: AsyncConnection, day: PersonDay) -> None:
        await change_holding(connection, ref, body, day)

    return await _edited(request, ref, caller_key, use="correct", edit=edit)


@router.post(f"{HOLDING}/amounts", response_model=SavedHoldingResponse)
async def add_new_amount(
    request: Request,
    ref: Holding,
    body: NewAmountFields,
    caller_key: CallerKey = None,
    idempotency_key: IdempotencyKey = None,
) -> JSONResponse:
    state = state_of(request)
    admission = Admission(caller_key, idempotency_key, ref.user_id, None)
    new_amount = NewAmountRequest(admission, ref.holding_id, body)
    save = add_amount(
        state.engine, new_amount, state.keys.caller_key, starts_on=plans_start_of(request)
    )
    return await _saved(request, admission, save, OK)


@router.patch(AMOUNT, response_model=HoldingDetailResponse)
async def fix(
    request: Request,
    ref: Holding,
    amount_id: uuid.UUID,
    body: AmountFixFields,
    caller_key: CallerKey = None,
) -> HoldingDetailResponse | JSONResponse:
    async def edit(connection: AsyncConnection, day: PersonDay) -> None:
        await fix_amount(connection, ref, amount_id, body, day)

    return await _edited(request, ref, caller_key, use="correct", edit=edit)


@router.delete(AMOUNT, response_model=HoldingDetailResponse)
async def delete_row(
    request: Request, ref: Holding, amount_id: uuid.UUID, caller_key: CallerKey = None
) -> HoldingDetailResponse | JSONResponse:
    async def edit(connection: AsyncConnection, _day: PersonDay) -> None:
        await delete_amount(connection, ref, amount_id)

    return await _edited(request, ref, caller_key, use="correct", edit=edit)


@router.post(f"{HOLDING}/close", response_model=HoldingDetailResponse)
async def close(
    request: Request, ref: Holding, body: CloseFields, caller_key: CallerKey = None
) -> HoldingDetailResponse | JSONResponse:
    async def edit(connection: AsyncConnection, day: PersonDay) -> None:
        await close_holding(connection, ref, body.closed_on, day)

    return await _edited(request, ref, caller_key, use="correct", edit=edit)
