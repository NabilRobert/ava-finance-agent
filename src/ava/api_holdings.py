"""Holdings over the API (D55, D54, slice A2), for the bot (and the web from A3).

POST   /v1/holdings/drafts                    a message read into a holding draft
PATCH  /v1/holdings/drafts/{draft_id}         ✏️ or a button: change it before ✅
POST   /v1/holdings/drafts/{draft_id}/confirm ✅: save it
DELETE /v1/holdings/drafts/{draft_id}         ❌: drop it
GET    /v1/people/{user_id}/worth             the total and its lines, as /aset shows them
GET    /v1/people/{user_id}/worth/history     the totals at each month end, plus today (AS13)

Every route but ❌ needs assets switched on (D51): otherwise `assets_off`. Dropping a
draft doesn't, so one made before assets went off can still be cleared. Drafting and saving
are recorded requests; reading the worth records nothing. The web's own holding routes
(add, the drawer) are in src/ava/api_holding_edits.py.
"""

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from sqlalchemy import RowMapping
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.api_shared import (
    CallerKey,
    IdempotencyKey,
    refusal_of,
    refused_read,
    result_response,
    state_of,
)
from ava.fields import BoundedDay
from ava.gates import Admission, RefusedError
from ava.holdings.confirm import (
    ConfirmRequest,
    HoldingDraftChange,
    change_holding_draft,
    confirm_holding_draft,
    discard_holding_draft,
)
from ava.holdings.custom_holding_kinds import kind_look_json, kind_rows
from ava.holdings.drafts import HoldingDraftRequest, assets_on_or_refuse, draft_holding
from ava.holdings.edits import person_day
from ava.holdings.worth import Line, Worth
from ava.holdings.worth_store import history_for, worth_for
from ava.metadata.vocabulary import RefusalReason
from ava.owners import home_currency_of, owner_now
from ava.request_fields import MessageFields

router = APIRouter()
NOT_FOUND = 404
CONFLICT = 409
PRICE_CREDIT = "goldprice.dev"  # its link must show wherever its prices do (D53)


class HoldingDraftBody(MessageFields):
    user_id: uuid.UUID


class HoldingChangeBody(HoldingDraftChange):
    user_id: uuid.UUID


@router.post("/v1/holdings/drafts")
async def draft_from_message(
    request: Request,
    body: HoldingDraftBody,
    caller_key: CallerKey = None,
    idempotency_key: IdempotencyKey = None,
) -> JSONResponse:
    state = state_of(request)
    admission = Admission(caller_key, idempotency_key, body.user_id, body.business_id)
    result = await draft_holding(
        state.engine,
        HoldingDraftRequest(admission, body.text),
        state.keys.caller_key,
        state.services.limits,
    )
    return result_response(result)


async def _assets_off(connection: AsyncConnection, admission: Admission) -> JSONResponse | None:
    """The refusal when assets are off: a change isn't a recorded request, so the gates
    that refuse a draft or a ✅ don't run for it."""
    try:
        await assets_on_or_refuse(connection, admission)
    except RefusedError as refused:
        return refused_read(refused)
    return None


@router.patch("/v1/holdings/drafts/{draft_id}", response_model=None)
async def change(
    request: Request, draft_id: uuid.UUID, body: HoldingChangeBody, caller_key: CallerKey = None
) -> dict[str, Any] | JSONResponse:
    state = state_of(request)
    admission = Admission(caller_key, None, body.user_id, None)
    async with state.engine.begin() as connection:
        refusal = await refusal_of(connection, admission)
        if refusal is None:
            refusal = await _assets_off(connection, admission)
    if refusal is not None:
        return refusal
    change_only = HoldingDraftChange(**body.model_dump(exclude={"user_id"}))
    shown = await change_holding_draft(state.engine, body.user_id, draft_id, change_only)
    if shown is None:
        raise HTTPException(status_code=NOT_FOUND, detail="no such holding draft of this person's")
    return shown


@router.post("/v1/holdings/drafts/{draft_id}/confirm")
async def confirm(
    request: Request,
    draft_id: uuid.UUID,
    user_id: Annotated[uuid.UUID, Query()],
    caller_key: CallerKey = None,
    idempotency_key: IdempotencyKey = None,
) -> JSONResponse:
    state = state_of(request)
    admission = Admission(caller_key, idempotency_key, user_id, None)
    result = await confirm_holding_draft(
        state.engine, ConfirmRequest(admission, draft_id), state.keys.caller_key
    )
    if result.get("status") == "problem":
        return JSONResponse(result, status_code=CONFLICT)
    return result_response(result)


@router.delete("/v1/holdings/drafts/{draft_id}", response_model=None)
async def discard(
    request: Request,
    draft_id: uuid.UUID,
    user_id: Annotated[uuid.UUID, Query()],
    caller_key: CallerKey = None,
) -> dict[str, str] | JSONResponse:
    state = state_of(request)
    async with state.engine.begin() as connection:
        refusal = await refusal_of(connection, Admission(caller_key, None, user_id, None))
    if refusal is not None:
        return refusal
    if not await discard_holding_draft(state.engine, user_id, draft_id):
        raise HTTPException(status_code=NOT_FOUND, detail="no such holding draft of this person's")
    return {"status": "discarded"}


def line_json(line: Line) -> dict[str, Any]:
    holding = line.holding
    price = line.price
    return {
        "holding_id": str(holding.holding_id),
        "side": str(holding.side),
        "kind": str(holding.kind),
        "name": holding.name,
        "unit": holding.unit,
        "amount_minor": line.amount_minor,
        "amount_on": str(line.amount_on),
        "value": line.value,
        "price": None if price is None else str(price.price),
        "price_at": None if price is None else price.fetched_at.isoformat(),
        "price_source": None if price is None else price.source,
        "is_estimate": line.is_estimate,
        "yearly_rate_bps": holding.yearly_rate_bps,
        "is_stale": line.is_stale,
        "custom_kind_id": _text_or_none(holding.custom_kind_id),
    }


def _text_or_none(value: object | None) -> str | None:
    return None if value is None else str(value)


def _worth_json(worth: Worth, kinds: list[RowMapping]) -> dict[str, Any]:
    """The total and its lines, with every one of the person's own kinds (D61), so one call
    draws the breakdown by kind."""
    return {
        "day": str(worth.day),
        "home_currency": worth.home,
        "owned": worth.owned,
        "owed": worth.owed,
        "net": worth.net,
        "excluded": worth.excluded,
        "lines": [line_json(line) for line in worth.lines],
        "custom_kinds": [kind_look_json(kind) for kind in kinds],
        "price_credit": PRICE_CREDIT,
    }


@router.get("/v1/people/{user_id}/worth", response_model=None)
async def read_worth(
    request: Request,
    user_id: uuid.UUID,
    day: BoundedDay | None = None,
    caller_key: CallerKey = None,
) -> dict[str, Any] | JSONResponse:
    state = state_of(request)
    async with state.engine.begin() as connection:
        refusal = await refusal_of(connection, Admission(caller_key, None, user_id, None))
        if refusal is not None:
            return refusal
        home = (await home_currency_of(connection, user_id)) or "IDR"
        today = (await owner_now(connection, user_id)).date()  # the person's own today
        worth = await worth_for(connection, user_id, str(home), day or today)
        kinds = await kind_rows(connection, user_id)
    if worth is None:
        return refused_read(RefusedError(RefusalReason.ASSETS_OFF))
    return _worth_json(worth, kinds)


def _point_json(worth: Worth) -> dict[str, Any]:
    return {
        "day": str(worth.day),
        "owned": worth.owned,
        "owed": worth.owed,
        "net": worth.net,
        "excluded": worth.excluded,
    }


@router.get("/v1/people/{user_id}/worth/history", response_model=None)
async def read_history(
    request: Request, user_id: uuid.UUID, caller_key: CallerKey = None
) -> dict[str, Any] | JSONResponse:
    """The Assets page's line: the totals only, no lines, so 100 holdings stay quick."""
    state = state_of(request)
    async with state.engine.begin() as connection:
        refusal = await refusal_of(connection, Admission(caller_key, None, user_id, None))
        if refusal is not None:
            return refusal
        day = await person_day(connection, user_id)
        history = await history_for(connection, user_id, day.home, day.today)
    if history is None:
        return refused_read(RefusedError(RefusalReason.ASSETS_OFF))
    return {"home_currency": day.home, "points": [_point_json(worth) for worth in history]}
