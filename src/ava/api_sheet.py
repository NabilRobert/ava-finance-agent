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
key every person route answers 503. Keeping a connected sheet up is api_sheet_manage.py.
"""

import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.agreement import Language
from ava.api_shared import CallerKey, refusal_of, refused_read, state_of
from ava.content.sheet_tables import (
    SheetLanguage,
    SheetTheme,
    sheet_connections,
    sheet_link_codes,
    sheet_updates,
)
from ava.content.tables import users
from ava.feature_choice import Choice, save_choice
from ava.fields import NoticeVersion
from ava.gates import Admission, RefusedError
from ava.metadata.vocabulary import AgreementChannel, Feature, RefusalReason
from ava.sheet.connect import CheckLimit, MissingTemplateError, SheetCheck, check_sheet
from ava.sheet.due import make_due
from ava.sheet.link import new_code, sheet_link
from ava.sheet.sealing import open_sheet_id
from ava.sheet.services import KEY_FILE_MISSING, SheetServices
from ava.sheet.stopped import StoppedSheet, stopped_sheet, write_stopped_line
from ava.sheet_entries_notice import NOTICE_VERSION as ENTRIES_NOTICE_VERSION
from ava.sheet_notice import NOTICE_VERSION, notice_text
from ava.worth_store import is_switched_on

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


def _iso(moment: datetime | None) -> str | None:
    return None if moment is None else moment.astimezone(UTC).isoformat()


async def _connection_view(
    connection: AsyncConnection, services: SheetServices, user_id: uuid.UUID
) -> dict[str, object] | None:
    found = await connection.execute(
        select(sheet_connections, sheet_updates.c.failing_since)
        .outerjoin(sheet_updates, sheet_updates.c.user_id == sheet_connections.c.user_id)
        .where(sheet_connections.c.user_id == user_id)
    )
    row = found.mappings().first()
    if row is None:
        return None
    sheet_id = await open_sheet_id(connection, services.master_key, user_id, row["sealed_sheet_id"])
    return {
        "status": str(row["status"]),
        "connected_at": _iso(row["connected_at"]),
        "written_at": _iso(row["written_at"]),
        # Google failing since then: after a day the card says Yosan keeps trying.
        "failing_since": _iso(row["failing_since"]),
        "lost_reason": row["lost_reason"],
        "link": sheet_link(sheet_id),
        "theme": str(row["theme"]),
        "language": str(row["language"]),
    }


@router.get("/v1/sheet/notice")
async def current_notice(language: Annotated[Language, Query()] = "id") -> dict[str, object]:
    return {"version": NOTICE_VERSION, "language": language, "text": notice_text(language)}


@router.get("/v1/people/{user_id}/sheet", response_model=None)
async def read_sheet(
    request: Request, user_id: uuid.UUID, caller_key: CallerKey = None
) -> dict[str, object] | JSONResponse:
    services = sheet_services_of(request)
    async with state_of(request).engine.begin() as connection:
        refusal = await refusal_of(connection, admission_for(user_id, caller_key))
        if refusal is not None:
            return refusal
        return {
            "assets_on": await is_switched_on(connection, user_id, Feature.ASSETS),
            "is_on": await is_switched_on(connection, user_id, Feature.GOOGLE_SHEET),
            "notice_version": NOTICE_VERSION,
            # The Catatan tabs' own switch (sheet 2.1, api_sheet_entries.py).
            "entries_on": await is_switched_on(connection, user_id, Feature.GOOGLE_SHEET_ENTRIES),
            "entries_notice_version": ENTRIES_NOTICE_VERSION,
            "address": services.sheets.address,
            # For "Updated 14 Dec 10:32" in the person's own time (D43), on both channels.
            "time_zone": await connection.scalar(
                select(users.c.time_zone).where(users.c.user_id == user_id)
            ),
            "connection": await _connection_view(connection, services, user_id),
        }


async def _disconnect(connection: AsyncConnection, user_id: uuid.UUID) -> None:
    for table in (sheet_connections, sheet_updates, sheet_link_codes):
        await connection.execute(delete(table).where(table.c.user_id == user_id))


async def _end_entries(
    connection: AsyncConnection, user_id: uuid.UUID, channel: AgreementChannel
) -> None:
    """Disconnecting ends the Catatan tabs too (sheet 2.1): a sheet connected later starts
    without them until they are switched on again, under their notice."""
    if await is_switched_on(connection, user_id, Feature.GOOGLE_SHEET_ENTRIES):
        off = Choice(Feature.GOOGLE_SHEET_ENTRIES, False, ENTRIES_NOTICE_VERSION, channel)
        await save_choice(connection, user_id, off, datetime.now(UTC))


@router.post("/v1/people/{user_id}/sheet/choice", response_model=None)
async def record_choice(
    request: Request, user_id: uuid.UUID, body: ChoiceBody, caller_key: CallerKey = None
) -> dict[str, object] | JSONResponse:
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
        refusal = await refusal_of(connection, admission_for(user_id, caller_key))
        if refusal is not None:
            return refusal
        if body.is_on and not await is_switched_on(connection, user_id, Feature.ASSETS):
            return refused_read(RefusedError(RefusalReason.ASSETS_OFF))
        if not body.is_on:
            if services is not None:
                stopped = await stopped_sheet(connection, services.master_key, user_id)
            await _disconnect(connection, user_id)
            await _end_entries(connection, user_id, body.channel)
        choice = Choice(Feature.GOOGLE_SHEET, body.is_on, body.notice_version, body.channel)
        await save_choice(connection, user_id, choice, datetime.now(UTC))
    if services is not None and stopped is not None:
        await write_stopped_line(services.sheets, stopped, datetime.now(UTC))
    return {"is_on": body.is_on, "notice_version": NOTICE_VERSION}


@router.post("/v1/people/{user_id}/sheet/code", response_model=None)
async def make_code(
    request: Request, user_id: uuid.UUID, caller_key: CallerKey = None
) -> dict[str, object] | JSONResponse:
    """A new code replaces the live one, so the web and Telegram always show the same."""
    services = sheet_services_of(request)
    async with state_of(request).engine.begin() as connection:
        refusal = await refusal_of(connection, admission_for(user_id, caller_key))
        refusal = refusal or await not_ready(connection, user_id)
        if refusal is not None:
            return refusal
        code = await new_code(connection, services.master_key, user_id, datetime.now(UTC))
    return {
        "code": code.code,
        "expires_at": _iso(code.expires_at),
        "address": services.sheets.address,
    }


@router.post("/v1/people/{user_id}/sheet/check", response_model=None)
async def check_link(
    request: Request, user_id: uuid.UUID, body: CheckBody, caller_key: CallerKey = None
) -> dict[str, object] | JSONResponse:
    """`connected`, or the first problem found (with a new code when the old one expired)."""
    services = sheet_services_of(request)
    check = SheetCheck(user_id, body.link, body.theme, body.language, datetime.now(UTC))
    async with state_of(request).engine.begin() as connection:
        refusal = await refusal_of(connection, admission_for(user_id, caller_key))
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
        return {"status": "connected"}
    answer: dict[str, object] = {"status": "problem", "problem": result.problem.value}
    if result.new_code is not None:
        answer["code"] = result.new_code.code
        answer["expires_at"] = _iso(result.new_code.expires_at)
    return answer
