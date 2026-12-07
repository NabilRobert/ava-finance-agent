"""The daily summary's routes (D42).

GET  /v1/daily-summaries/due                 every summary whose time has come, for the bot
POST /v1/daily-summaries/{user_id}/sent      the bot sent it: don't send that day again
GET  /v1/people/{user_id}/daily-summary      whether the person gets it, and at what time
PUT  /v1/people/{user_id}/daily-summary      turn it on or off, or change the time
GET  /v1/people/{user_id}/daily-summary/preview  today so far, for the web's preview

The bot and the web call these with the caller key, like every route; the work is in
daily_summary.py.
"""

import uuid
from datetime import UTC, date, datetime, time
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from ava.api_shared import CallerKey, refusal_of, require_caller, state_of
from ava.daily_summary import (
    SummarySettings,
    change_summary_settings,
    due_summaries,
    mark_sent,
    preview_summary,
    summary_settings,
)
from ava.gates import Admission, is_pending_deletion

router = APIRouter()
NOT_FOUND = 404


class SentBody(BaseModel):
    day: date


class SummarySettingsBody(BaseModel):
    is_enabled: bool | None = None
    at: time | None = None  # "21:30"; seconds are dropped


def _as_json(settings: SummarySettings) -> dict[str, Any]:
    return {"is_enabled": settings.is_enabled, "at": settings.at.strftime("%H:%M")}


def _unknown_person() -> HTTPException:
    return HTTPException(status_code=NOT_FOUND, detail="no Ava user with this id")


@router.get("/v1/daily-summaries/due")
async def due(request: Request, caller_key: CallerKey = None) -> dict[str, Any]:
    state = state_of(request)
    require_caller(state, caller_key)
    async with state.engine.begin() as connection:
        summaries = await due_summaries(connection, datetime.now(UTC))
    return {"summaries": [summary.as_json() for summary in summaries]}


@router.post("/v1/daily-summaries/{user_id}/sent")
async def sent(
    request: Request, user_id: uuid.UUID, body: SentBody, caller_key: CallerKey = None
) -> dict[str, str]:
    state = state_of(request)
    require_caller(state, caller_key)
    async with state.engine.begin() as connection:
        is_marked = await mark_sent(connection, user_id, body.day)
    if not is_marked:
        raise _unknown_person()
    return {"status": "sent"}


@router.get("/v1/people/{user_id}/daily-summary")
async def read_settings(
    request: Request, user_id: uuid.UUID, caller_key: CallerKey = None
) -> dict[str, Any]:
    state = state_of(request)
    require_caller(state, caller_key)
    async with state.engine.connect() as connection:
        settings = await summary_settings(connection, user_id)
    if settings is None:
        raise _unknown_person()
    return _as_json(settings)


@router.put("/v1/people/{user_id}/daily-summary")
async def change_settings(
    request: Request, user_id: uuid.UUID, body: SummarySettingsBody, caller_key: CallerKey = None
) -> dict[str, Any]:
    state = state_of(request)
    require_caller(state, caller_key)
    async with state.engine.begin() as connection:
        if await is_pending_deletion(connection, user_id):
            raise _unknown_person()
        settings = await change_summary_settings(connection, user_id, body.is_enabled, body.at)
    if settings is None:
        raise _unknown_person()
    return _as_json(settings)


@router.get("/v1/people/{user_id}/daily-summary/preview")
async def preview(
    request: Request, user_id: uuid.UUID, caller_key: CallerKey = None
) -> JSONResponse:
    state = state_of(request)
    require_caller(state, caller_key)
    admission = Admission(caller_key, None, user_id, None)
    async with state.engine.begin() as connection:
        refusal = await refusal_of(connection, admission)
        if refusal is not None:
            return refusal
        summary = await preview_summary(connection, user_id, datetime.now(UTC))
    return JSONResponse(summary.as_json())
