"""The Google Sheet's opt-in and connecting a sheet (A6a, D62), for the bot and the web.

GET  /v1/sheet/notice?language=id        the sheet notice's version and text
GET  /v1/people/{user_id}/sheet          assets on, the sheet agreed, the connection (its
                                         link only here, for the person), Yosan's address
POST /v1/people/{user_id}/sheet/choice   on (assets on, the current notice) or off
POST /v1/people/{user_id}/sheet/code     a new A1 code, its expiry and Yosan's address
POST /v1/people/{user_id}/sheet/check    a pasted link checked, and connected when it passes

Each choice is a `feature_choices` row under `google_sheet`, as assets' are (D49). Switching
off deletes the connection, its queue row and the code; the sheet stays in the person's
Drive, untouched (design, section 4), apart from one "stopped" line Yosan writes on it, as
it does on the old sheet when a new one replaces it (src/ava/sheet/stopped.py). These are
settings and reads behind the people gates (G3, G4), not recorded requests. With no Google
key every person route answers 503. Keeping a connected sheet up is api/sheet_manage.py.
"""

import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.agreement import Language
from ava.api.shared import CallerKey, plans_start_of, refusal_of, refused_read, state_of
from ava.api.sheet_models import (
    SheetCheckResponse,
    SheetCodeResponse,
    SheetConnectionResponse,
    SheetNoticeResponse,
    SheetStateResponse,
    SheetSwitchResponse,
)
from ava.content.sheet_tables import (
    SheetLanguage,
    SheetTheme,
    sheet_connections,
    sheet_updates,
)
from ava.content.tables import users
from ava.feature_choice import Choice, save_choice
from ava.holdings.worth_store import is_switched_on
from ava.metadata.vocabulary import AgreementChannel, Feature, RefusalReason
from ava.notices.sheet import NOTICE_VERSION, notice_text
from ava.notices.sheet_entries import NOTICE_VERSION as ENTRIES_NOTICE_VERSION
from ava.offered_languages import offered_choice
from ava.request.fields import NoticeVersion
from ava.request.gates import Admission, RefusedError, Use
from ava.sheet.connect import CheckLimit, MissingTemplateError, SheetCheck, check_sheet
from ava.sheet.due import make_due
from ava.sheet.link import new_code, sheet_link
from ava.sheet.sealing import open_sheet_id
from ava.sheet.services import KEY_FILE_MISSING, SheetServices
from ava.sheet.stopped import StoppedSheet, stopped_sheet, write_stopped_line
from ava.sheet.switch_off import disconnect

router = APIRouter()
STALE_NOTICE = 409
FORBIDDEN = 403
SERVICE_UNAVAILABLE = 503
MAX_LINK_CHARS = 2000  # a Sheets link with its tab and range is well under this
SHEET_OFF = "the Google Sheet is switched off: show the sheet notice and switch it on first"
CHECK_LIMIT = CheckLimit()  # one per process, so the bot's and the web's checks count together


class ChoiceBody(BaseModel):
    is_on: bool
    notice_version: NoticeVersion
    channel: AgreementChannel


class CheckBody(BaseModel):
    link: str = Field(max_length=MAX_LINK_CHARS)
    theme: SheetTheme | None = None  # None: FF4, the default (a Telegram connect)
    language: SheetLanguage | None = None  # None: the person's own language

    @field_validator("language")
    @classmethod
    def _offered(cls, language: SheetLanguage | None) -> SheetLanguage | None:
        """Only an offered language may be chosen (D154); the enum keeps all three."""
        return offered_choice(language)


def sheet_services_of(request: Request) -> SheetServices:
    services = state_of(request).sheet
    if services is None:
        raise HTTPException(status_code=SERVICE_UNAVAILABLE, detail=KEY_FILE_MISSING)
    return services


def admission_for(user_id: uuid.UUID, caller_key: str | None) -> Admission:
    return Admission(caller_key, None, user_id, None)


async def not_ready(connection: AsyncConnection, user_id: uuid.UUID) -> JSONResponse | None:
    """Codes and checks need assets on, then the sheet agreed (design, section 1)."""
    if not await is_switched_on(connection, user_id, Feature.ASSETS):
        return refused_read(RefusedError(RefusalReason.ASSETS_OFF))
    if not await is_switched_on(connection, user_id, Feature.GOOGLE_SHEET):
        return JSONResponse({"detail": SHEET_OFF}, status_code=FORBIDDEN)
    return None


def _iso(moment: datetime) -> str:
    return moment.astimezone(UTC).isoformat()


def _iso_or_none(moment: datetime | None) -> str | None:
    return None if moment is None else _iso(moment)


async def _connection_view(
    connection: AsyncConnection, services: SheetServices, user_id: uuid.UUID
) -> SheetConnectionResponse | None:
    found = await connection.execute(
        select(sheet_connections, sheet_updates.c.failing_since)
        .outerjoin(sheet_updates, sheet_updates.c.user_id == sheet_connections.c.user_id)
        .where(sheet_connections.c.user_id == user_id)
    )
    row = found.mappings().first()
    if row is None:
        return None
    sheet_id = await open_sheet_id(connection, services.master_key, user_id, row["sealed_sheet_id"])
    return SheetConnectionResponse(
        status=row["status"],
        connected_at=_iso(row["connected_at"]),
        written_at=_iso_or_none(row["written_at"]),
        failing_since=_iso_or_none(row["failing_since"]),
        lost_reason=row["lost_reason"],
        link=sheet_link(sheet_id),
        theme=row["theme"],
        language=row["language"],
    )


async def _time_zone(connection: AsyncConnection, user_id: uuid.UUID) -> str:
    """The person's own time zone. Their row is there: the people gates have just read it."""
    found = await connection.execute(select(users.c.time_zone).where(users.c.user_id == user_id))
    return found.scalar_one()


@router.get("/v1/sheet/notice", response_model=SheetNoticeResponse)
async def current_notice(language: Annotated[Language, Query()] = "id") -> SheetNoticeResponse:
    return SheetNoticeResponse(
        version=NOTICE_VERSION, language=language, text=notice_text(language)
    )


@router.get("/v1/people/{user_id}/sheet", response_model=SheetStateResponse)
async def read_sheet(
    request: Request, user_id: uuid.UUID, caller_key: CallerKey = None
) -> SheetStateResponse | JSONResponse:
    services = sheet_services_of(request)
    async with state_of(request).engine.begin() as connection:
        refusal = await refusal_of(
            connection,
            admission_for(user_id, caller_key),
            "read",
            starts_on=plans_start_of(request),
        )
        if refusal is not None:
            return refusal
        return SheetStateResponse(
            assets_on=await is_switched_on(connection, user_id, Feature.ASSETS),
            is_on=await is_switched_on(connection, user_id, Feature.GOOGLE_SHEET),
            notice_version=NOTICE_VERSION,
            entries_on=await is_switched_on(connection, user_id, Feature.GOOGLE_SHEET_ENTRIES),
            entries_notice_version=ENTRIES_NOTICE_VERSION,
            address=services.sheets.address,
            time_zone=await _time_zone(connection, user_id),
            connection=await _connection_view(connection, services, user_id),
        )


@router.post("/v1/people/{user_id}/sheet/choice", response_model=SheetSwitchResponse)
async def record_choice(
    request: Request, user_id: uuid.UUID, body: ChoiceBody, caller_key: CallerKey = None
) -> SheetSwitchResponse | JSONResponse:
    """Nobody switches on under a notice they weren't shown: a stale version is refused.
    Switching off needs no Google key: it only deletes Yosan's own rows."""
    services = state_of(request).sheet
    if body.is_on:
        sheet_services_of(request)
    stopped: StoppedSheet | None = None
    if body.is_on and body.notice_version != NOTICE_VERSION:
        raise HTTPException(
            status_code=STALE_NOTICE,
            detail=f"the sheet notice is now version {NOTICE_VERSION}: show it again",
        )
    async with state_of(request).engine.begin() as connection:
        # Switching off withdraws a use of their data, so a Freeze doesn't stop it (D102).
        use: Use = "record" if body.is_on else "correct"
        refusal = await refusal_of(
            connection, admission_for(user_id, caller_key), use, starts_on=plans_start_of(request)
        )
        if refusal is not None:
            return refusal
        if body.is_on and not await is_switched_on(connection, user_id, Feature.ASSETS):
            return refused_read(RefusedError(RefusalReason.ASSETS_OFF))
        if not body.is_on:
            stopped = await disconnect(connection, services, user_id, body.channel)
        choice = Choice(Feature.GOOGLE_SHEET, body.is_on, body.notice_version, body.channel)
        await save_choice(connection, user_id, choice, datetime.now(UTC))
    if services is not None and stopped is not None:
        await write_stopped_line(services.sheets, stopped, datetime.now(UTC))
    return SheetSwitchResponse(is_on=body.is_on, notice_version=NOTICE_VERSION)


@router.post("/v1/people/{user_id}/sheet/code", response_model=SheetCodeResponse)
async def make_code(
    request: Request, user_id: uuid.UUID, caller_key: CallerKey = None
) -> SheetCodeResponse | JSONResponse:
    """A new code replaces the live one, so the web and Telegram always show the same."""
    services = sheet_services_of(request)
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
        code = await new_code(connection, services.master_key, user_id, datetime.now(UTC))
    return SheetCodeResponse(
        code=code.code, expires_at=_iso(code.expires_at), address=services.sheets.address
    )


# Unset fields stay out of the JSON: a new code's two fields come only with code_expired.
@router.post(
    "/v1/people/{user_id}/sheet/check",
    response_model=SheetCheckResponse,
    response_model_exclude_unset=True,
)
async def check_link(
    request: Request, user_id: uuid.UUID, body: CheckBody, caller_key: CallerKey = None
) -> SheetCheckResponse | JSONResponse:
    """`connected`, or the first problem found (with a new code when the old one expired)."""
    services = sheet_services_of(request)
    check = SheetCheck(user_id, body.link, body.theme, body.language, datetime.now(UTC))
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
        replaced = await stopped_sheet(connection, services.master_key, user_id)  # Ganti sheet
        try:
            result = await check_sheet(connection, services, CHECK_LIMIT, check)
        except MissingTemplateError as error:
            raise HTTPException(status_code=SERVICE_UNAVAILABLE, detail=str(error)) from None
        if result.problem is None and await is_switched_on(
            connection, user_id, Feature.GOOGLE_SHEET_ENTRIES
        ):
            await make_due(connection, user_id, check.now)  # Ganti sheet: Catatan comes along
    if result.problem is None:
        if replaced is not None:  # never the new one: it couldn't pass as empty
            await write_stopped_line(services.sheets, replaced, check.now)
        return SheetCheckResponse(status="connected")
    if result.new_code is None:
        return SheetCheckResponse(status="problem", problem=result.problem)
    return SheetCheckResponse(
        status="problem",
        problem=result.problem,
        code=result.new_code.code,
        expires_at=_iso(result.new_code.expires_at),
    )
