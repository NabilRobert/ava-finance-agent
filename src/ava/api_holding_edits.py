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
holding or an amount is a recorded request (src/ava/holding_saves.py); the rest are edits
(src/ava/holding_edits.py). A value Yosan won't keep is a 422 naming the reason.

This router is included after the deletion one, so /holdings/deletion is never read as a
holding id.
"""

import uuid
from collections.abc import Awaitable, Callable, Generator
from contextlib import contextmanager
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from sqlalchemy import RowMapping
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.api_holdings import line_json
from ava.api_shared import (
    CallerKey,
    IdempotencyKey,
    refusal_of,
    refused_read,
    result_response,
    state_of,
)
from ava.gates import Admission, RefusedError
from ava.holding_confirm import ChangeProblemError
from ava.holding_edits import (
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
from ava.holding_fields import (
    AmountFixFields,
    CloseFields,
    HoldingChangeFields,
    NewAmountFields,
    NewHoldingFields,
)
from ava.holding_saves import NewAmountRequest, NewHoldingRequest, add_amount, add_holding
from ava.metadata.vocabulary import Feature, RefusalReason
from ava.worth import worth_on
from ava.worth_store import is_switched_on, load_holdings, load_price_book

router = APIRouter()
CREATED = 201
OK = 200
NOT_FOUND = 404
UNPROCESSABLE = 422
NO_SUCH_HOLDING = "no such holding of this person's"

# One change to a locked holding, given where the person is; the route shows the result.
Edit = Callable[[AsyncConnection, PersonDay], Awaitable[None]]


def _amount_json(row: RowMapping) -> dict[str, Any]:
    edited_at = row["edited_at"]
    return {
        "amount_id": str(row["amount_id"]),
        "on_day": str(row["on_day"]),
        "amount_minor": row["amount_minor"],
        "edited_at": None if edited_at is None else edited_at.isoformat(),
    }


def _changed_on(rows: list[RowMapping], day: PersonDay) -> str | None:
    """The day, where the person is, that its newest row was written or fixed."""
    moments = [row["edited_at"] or row["created_at"] for row in rows]
    return max(moments).astimezone(day.zone).date().isoformat() if moments else None


async def holding_detail(
    connection: AsyncConnection, ref: HoldingRef, day: PersonDay
) -> dict[str, Any]:
    """The drawer's holding: its details, its rows newest first, and today's line."""
    found = await load_holdings(connection, ref.user_id, only=ref.holding_id)
    if not found:
        raise NoSuchHoldingError
    holding = found[0]
    book = await load_price_book(connection, {holding.unit}, day.home)
    lines = worth_on([holding], book, day.home, day.today).lines
    rows = await amount_rows(connection, ref)
    is_open = holding.closed_on is None
    return {
        "holding_id": str(holding.holding_id),
        "side": str(holding.side),
        "kind": str(holding.kind),
        "custom_kind_id": None if holding.custom_kind_id is None else str(holding.custom_kind_id),
        "name": holding.name,
        "description": holding.description,
        "unit": holding.unit,
        "added_on": str(holding.added_on),
        "changed_on": _changed_on(rows, day) or str(holding.added_on),
        "closed_on": None if is_open else str(holding.closed_on),
        "yearly_rate_bps": holding.yearly_rate_bps,
        "purchase_price_minor": holding.purchase_price_minor,
        "purchase_currency": holding.purchase_currency,
        "purchase_on": None if holding.purchase_on is None else str(holding.purchase_on),
        "amounts": [_amount_json(row) for row in rows],
        "line": line_json(lines[0]) if lines and is_open else None,
    }


@contextmanager
def _problems_as_http() -> Generator[None]:
    """A value Yosan won't keep is a 422 naming it; another person's id a 404. Raising out
    of the transaction rolls back anything the edit wrote."""
    try:
        yield
    except ChangeProblemError as problem:
        raise HTTPException(status_code=UNPROCESSABLE, detail=problem.reason) from None
    except NoSuchHoldingError:
        raise HTTPException(status_code=NOT_FOUND, detail=NO_SUCH_HOLDING) from None


async def _edited(
    request: Request, ref: HoldingRef, caller_key: str | None, edit: Edit | None = None
) -> dict[str, Any] | JSONResponse:
    """The people gates, the assets switch, the edit (if any), then the holding as it reads."""
    async with state_of(request).engine.begin() as connection:
        refusal = await refusal_of(connection, Admission(caller_key, None, ref.user_id, None))
        if refusal is not None:
            return refusal
        if not await is_switched_on(connection, ref.user_id, Feature.ASSETS):
            return refused_read(RefusedError(RefusalReason.ASSETS_OFF))
        with _problems_as_http():
            day = await person_day(connection, ref.user_id)
            if edit is not None:
                await edit(connection, day)
            return await holding_detail(connection, ref, day)


async def _saved(
    request: Request, admission: Admission, save: Awaitable[dict[str, Any]], status: int
) -> JSONResponse:
    """A recorded save, answered with the holding's detail (a refusal as it came). A repeat
    of the same idempotency key shows the holding as it reads now."""
    with _problems_as_http():
        saved = await save
    if saved.get("status") != "saved":
        return result_response(saved)
    ref = HoldingRef(admission.user_id, uuid.UUID(saved["holding_id"]))
    shown = await _edited(request, ref, admission.caller_key)
    if isinstance(shown, JSONResponse):
        return shown
    return JSONResponse({"request_id": saved["request_id"], **shown}, status_code=status)


def _holding_path(user_id: uuid.UUID, holding_id: uuid.UUID) -> HoldingRef:
    return HoldingRef(user_id, holding_id)


# The person and the holding, from the path.
Holding = Annotated[HoldingRef, Depends(_holding_path)]
HOLDING = "/v1/people/{user_id}/holdings/{holding_id}"
AMOUNT = f"{HOLDING}/amounts/{{amount_id}}"


@router.get(HOLDING, response_model=None)
async def read_holding(
    request: Request, ref: Holding, caller_key: CallerKey = None
) -> dict[str, Any] | JSONResponse:
    return await _edited(request, ref, caller_key)


@router.post("/v1/people/{user_id}/holdings", response_model=None)
async def add(
    request: Request,
    user_id: uuid.UUID,
    body: NewHoldingFields,
    caller_key: CallerKey = None,
    idempotency_key: IdempotencyKey = None,
) -> JSONResponse:
    state = state_of(request)
    admission = Admission(caller_key, idempotency_key, user_id, None)
    save = add_holding(state.engine, NewHoldingRequest(admission, body), state.keys.caller_key)
    return await _saved(request, admission, save, CREATED)


@router.patch(HOLDING, response_model=None)
async def change(
    request: Request, ref: Holding, body: HoldingChangeFields, caller_key: CallerKey = None
) -> dict[str, Any] | JSONResponse:
    async def edit(connection: AsyncConnection, day: PersonDay) -> None:
        await change_holding(connection, ref, body, day)

    return await _edited(request, ref, caller_key, edit)


@router.post(f"{HOLDING}/amounts", response_model=None)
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
    save = add_amount(state.engine, new_amount, state.keys.caller_key)
    return await _saved(request, admission, save, OK)


@router.patch(AMOUNT, response_model=None)
async def fix(
    request: Request,
    ref: Holding,
    amount_id: uuid.UUID,
    body: AmountFixFields,
    caller_key: CallerKey = None,
) -> dict[str, Any] | JSONResponse:
    async def edit(connection: AsyncConnection, day: PersonDay) -> None:
        await fix_amount(connection, ref, amount_id, body, day)

    return await _edited(request, ref, caller_key, edit)


@router.delete(AMOUNT, response_model=None)
async def delete_row(
    request: Request, ref: Holding, amount_id: uuid.UUID, caller_key: CallerKey = None
) -> dict[str, Any] | JSONResponse:
    async def edit(connection: AsyncConnection, _day: PersonDay) -> None:
        await delete_amount(connection, ref, amount_id)

    return await _edited(request, ref, caller_key, edit)


@router.post(f"{HOLDING}/close", response_model=None)
async def close(
    request: Request, ref: Holding, body: CloseFields, caller_key: CallerKey = None
) -> dict[str, Any] | JSONResponse:
    async def edit(connection: AsyncConnection, day: PersonDay) -> None:
        await close_holding(connection, ref, body.closed_on, day)

    return await _edited(request, ref, caller_key, edit)
