"""A connected Google Sheet kept up (A6a, D62): the buttons on the web card and on `/sheet`,
and the bot's one message for a lost sheet. Connecting is src/ava/api/sheet.py.

POST  /v1/people/{user_id}/sheet/refresh     Perbarui sekarang: due now, once a minute at most
PATCH /v1/people/{user_id}/sheet             Bahasa sheet, or the web's theme
POST  /v1/people/{user_id}/sheet/retry       🔁 Coba lagi on a lost or paused sheet: one write
GET   /v1/sheet/lost                         losses not told yet, for the bot
POST  /v1/people/{user_id}/sheet/lost-told   the bot told this loss: never again

Like the connecting routes, these sit behind the people gates (G3, G4) and answer 503 with no
Google key, except the bot's two, which only read and mark Yosan's own rows.
"""

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from limits import RateLimitItemPerMinute
from limits.storage import MemoryStorage
from limits.strategies import MovingWindowRateLimiter
from pydantic import BaseModel, field_validator
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.api.shared import CallerKey, plans_start_of, refusal_of, state_of
from ava.api.sheet import admission_for, not_ready, sheet_services_of
from ava.api.sheet_models import (
    LostSheetResponse,
    LostSheetsResponse,
    SheetRefreshResponse,
    SheetRetryResponse,
    SheetSettingsResponse,
    SheetToldResponse,
)
from ava.content.sheet_tables import SheetLanguage, SheetStatus, SheetTheme, sheet_connections
from ava.offered_languages import offered_choice
from ava.sheet.due import make_due
from ava.sheet.notices import lost_to_tell, mark_told
from ava.sheet.render import render_parts
from ava.sheet.retry import RetryAnswer, reopen, try_again

router = APIRouter()
CONFLICT = 409
NOT_FOUND = 404
TOO_MANY_REQUESTS = 429
NO_SHEET = "no sheet is connected: connect one first"
LOST = "the sheet is lost: share it again with Yosan, then use Coba lagi"
PAUSED = "the sheet is paused: Google refused Yosan's own request, and the admin is told"
NOT_LOST = "the sheet isn't lost or paused: there's nothing to try again"
REFRESHED_RECENTLY = "the sheet was refreshed less than a minute ago: wait a little"


class RefreshLimit:
    """Perbarui sekarang at most once a minute per person (design, section 4), so one person
    can't use up the write quota every sheet shares. In memory, as the check limit is."""

    def __init__(self) -> None:
        self._limit = RateLimitItemPerMinute(1)
        self._limiter = MovingWindowRateLimiter(MemoryStorage())

    def admit(self, user_id: uuid.UUID) -> bool:
        return self._limiter.hit(self._limit, str(user_id), "sheet refresh")


REFRESH_LIMIT = RefreshLimit()


class SettingsBody(BaseModel):
    language: SheetLanguage | None = None
    theme: SheetTheme | None = None

    @field_validator("language")
    @classmethod
    def _offered(cls, language: SheetLanguage | None) -> SheetLanguage | None:
        """Only an offered language may be chosen (D154); the enum keeps all three."""
        return offered_choice(language)


class ToldBody(BaseModel):
    lost_at: datetime


def _refused(status_code: int, detail: str) -> JSONResponse:
    return JSONResponse({"detail": detail}, status_code=status_code)


async def _status(connection: AsyncConnection, user_id: uuid.UUID) -> SheetStatus | None:
    found = await connection.scalar(
        select(sheet_connections.c.status).where(sheet_connections.c.user_id == user_id)
    )
    return None if found is None else SheetStatus(found)


@router.post("/v1/people/{user_id}/sheet/refresh", response_model=SheetRefreshResponse)
async def refresh(
    request: Request, user_id: uuid.UUID, caller_key: CallerKey = None
) -> SheetRefreshResponse | JSONResponse:
    sheet_services_of(request)
    async with state_of(request).engine.begin() as connection:
        refusal = await refusal_of(
            connection,
            admission_for(user_id, caller_key),
            "record",
            starts_on=plans_start_of(request),
        )
        refusal = refusal or await not_ready(connection, user_id)
        if refusal is not None:
            return refusal
        status = await _status(connection, user_id)
        if status is None:
            return _refused(NOT_FOUND, NO_SHEET)
        if status != SheetStatus.CONNECTED:
            return _refused(CONFLICT, PAUSED if status == SheetStatus.PAUSED else LOST)
        if not REFRESH_LIMIT.admit(user_id):
            return _refused(TOO_MANY_REQUESTS, REFRESHED_RECENTLY)
        await make_due(connection, user_id, datetime.now(UTC))
    return SheetRefreshResponse(status="due")


@router.patch("/v1/people/{user_id}/sheet", response_model=SheetSettingsResponse)
async def change_settings(
    request: Request, user_id: uuid.UUID, body: SettingsBody, caller_key: CallerKey = None
) -> SheetSettingsResponse | JSONResponse:
    """The sheet's language or theme. A change makes the sheet due by itself (migration
    0038's trigger), so the next write redraws both tabs."""
    sheet_services_of(request)
    changes = body.model_dump(exclude_none=True)
    async with state_of(request).engine.begin() as connection:
        refusal = await refusal_of(
            connection,
            admission_for(user_id, caller_key),
            "correct",
            starts_on=plans_start_of(request),
        )
        refusal = refusal or await not_ready(connection, user_id)
        if refusal is not None:
            return refusal
        if await _status(connection, user_id) is None:
            return _refused(NOT_FOUND, NO_SHEET)
        if changes:
            await connection.execute(
                update(sheet_connections)
                .where(sheet_connections.c.user_id == user_id)
                .values(**changes)
            )
        found = await connection.execute(
            select(sheet_connections.c.language, sheet_connections.c.theme).where(
                sheet_connections.c.user_id == user_id
            )
        )
        row = found.one()
    return SheetSettingsResponse(language=row.language, theme=row.theme)


# Unset fields stay out of the JSON: `problem` comes only with a problem.
@router.post(
    "/v1/people/{user_id}/sheet/retry",
    response_model=SheetRetryResponse,
    response_model_exclude_unset=True,
)
async def retry(
    request: Request, user_id: uuid.UUID, caller_key: CallerKey = None
) -> SheetRetryResponse | JSONResponse:
    """`connected`, `paused`, or the problem Google still has with the sheet."""
    services = sheet_services_of(request)
    engine = state_of(request).engine
    async with engine.begin() as connection:
        refusal = await refusal_of(
            connection,
            admission_for(user_id, caller_key),
            "record",
            starts_on=plans_start_of(request),
        )
        refusal = refusal or await not_ready(connection, user_id)
        if refusal is not None:
            return refusal
        now = datetime.now(UTC)  # one moment for both: the loss a failed retry finds is told
        if not await reopen(connection, user_id, now):
            return _refused(CONFLICT, NOT_LOST)
    answer = await try_again(engine, services, user_id, now, render_parts)
    if answer == RetryAnswer.CONNECTED:
        return SheetRetryResponse(status="connected")
    if answer == RetryAnswer.PAUSED:
        return SheetRetryResponse(status="paused")
    return SheetRetryResponse(status="problem", problem=answer)


@router.get("/v1/sheet/lost", response_model=LostSheetsResponse)
async def lost(request: Request) -> LostSheetsResponse:
    async with state_of(request).engine.begin() as connection:
        losses = await lost_to_tell(
            connection, datetime.now(UTC), starts_on=plans_start_of(request)
        )
    sheets = [LostSheetResponse.model_validate(loss.as_json()) for loss in losses]
    return LostSheetsResponse(sheets=sheets)


@router.post("/v1/people/{user_id}/sheet/lost-told", response_model=SheetToldResponse)
async def lost_told(request: Request, user_id: uuid.UUID, body: ToldBody) -> SheetToldResponse:
    """`gone` when the loss was already fixed, replaced or disconnected: nothing to mark."""
    async with state_of(request).engine.begin() as connection:
        is_marked = await mark_told(connection, user_id, body.lost_at)
    return SheetToldResponse(status="told" if is_marked else "gone")
