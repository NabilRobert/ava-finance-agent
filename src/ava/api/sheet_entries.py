"""The sheet's Catatan and Per bulan tabs (sheet 2.1, section 2), for the bot and the web.

GET  /v1/sheet/entries-notice?language=id     the tabs' notice: its version and text
POST /v1/people/{user_id}/sheet/entries       on (a connected sheet, the current notice) or off

Each choice is a `feature_choices` row under `google_sheet_entries` (D49): off by default, so
nobody connected before re-accepts anything. Switching on makes the sheet due now; the
update copies both tabs from the theme's template and fills them (src/ava/sheet/update.py).
Switching off stops the writes and writes one "stopped" line on the two tabs; their rows
stay, since Yosan never empties a person's sheet (design, section 4). Their ids are kept, so
switching on again rewrites the same two tabs: a second copy would share their names, which
Google refuses, failing the whole write. Each switch forgets their last write's hash, so the
next update rewrites them even when no entry changed (the stopped line goes again). A switch
to where it already is changes nothing: the stopped line is a Google write straight from the
request, and repeated taps on off would spend the quota every sheet shares. For the same
reason a person switches at most `SWITCHES_PER_HOUR` times an hour (429 `rate_limited`
after): plenty to undo a mistake, a wall for a script flipping it on and off.
Reading the switch is GET /v1/people/{user_id}/sheet (`entries_on`, in api/sheet.py).
"""

import uuid
from dataclasses import replace
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.agreement import Language
from ava.api.shared import CallerKey, plans_start_of, refusal_of, refused_read, state_of
from ava.api.sheet import STALE_NOTICE, admission_for, not_ready, sheet_services_of
from ava.api.sheet_models import SheetNoticeResponse, SheetSwitchResponse
from ava.content.sheet_tables import sheet_connections
from ava.feature_choice import Choice, save_choice
from ava.holdings.worth_store import is_switched_on
from ava.limits.rate_limits import HourlyLimit
from ava.metadata.vocabulary import AgreementChannel, Feature, RefusalReason
from ava.notices.sheet_entries import NOTICE_VERSION, notice_text
from ava.request.fields import NoticeVersion
from ava.request.gates import RefusedError, Use
from ava.sheet.due import make_due
from ava.sheet.stopped import StoppedSheet, stopped_sheet, write_stopped_line
from ava.sheet.templates import ENTRIES_INDEX

router = APIRouter()
CONFLICT = 409
SWITCHES_PER_HOUR = 10
SWITCH_LIMIT = HourlyLimit(SWITCHES_PER_HOUR, "catatan switch")
NOT_CONNECTED = "no sheet is connected: connect one first, then switch Catatan on"


class EntriesChoiceBody(BaseModel):
    is_on: bool
    notice_version: NoticeVersion
    channel: AgreementChannel


async def _is_connected(connection: AsyncConnection, user_id: uuid.UUID) -> bool:
    found = await connection.scalar(
        select(sheet_connections.c.user_id).where(sheet_connections.c.user_id == user_id)
    )
    return found is not None


async def _forget_entries_write(connection: AsyncConnection, user_id: uuid.UUID) -> None:
    await connection.execute(
        update(sheet_connections)
        .where(sheet_connections.c.user_id == user_id)
        .values(entries_written_hash=None)
    )


async def _stopped_entries(
    connection: AsyncConnection, master_key: bytes, user_id: uuid.UUID
) -> StoppedSheet | None:
    """The Catatan tabs to write the stopped line on; None when they were never copied in."""
    sheet = await stopped_sheet(connection, master_key, user_id)
    if sheet is None or len(sheet.tab_ids) <= ENTRIES_INDEX:
        return None
    return replace(sheet, tab_ids=sheet.tab_ids[ENTRIES_INDEX:], is_entries_only=True)


@router.get("/v1/sheet/entries-notice", response_model=SheetNoticeResponse)
async def current_notice(language: Annotated[Language, Query()] = "id") -> SheetNoticeResponse:
    return SheetNoticeResponse(
        version=NOTICE_VERSION, language=language, text=notice_text(language)
    )


@router.post("/v1/people/{user_id}/sheet/entries", response_model=SheetSwitchResponse)
async def choose_entries(
    request: Request, user_id: uuid.UUID, body: EntriesChoiceBody, caller_key: CallerKey = None
) -> SheetSwitchResponse | JSONResponse:
    """Nobody switches on under a notice they weren't shown: a stale version is refused."""
    services = sheet_services_of(request)
    if body.is_on and body.notice_version != NOTICE_VERSION:
        raise HTTPException(
            status_code=STALE_NOTICE,
            detail=f"the Catatan notice is now version {NOTICE_VERSION}: show it again",
        )
    now = datetime.now(UTC)
    stopped: StoppedSheet | None = None
    async with state_of(request).engine.begin() as connection:
        # Switching off withdraws a use of their data, so a Freeze doesn't stop it (D102).
        use: Use = "record" if body.is_on else "correct"
        refusal = await refusal_of(
            connection, admission_for(user_id, caller_key), use, starts_on=plans_start_of(request)
        )
        refusal = refusal or await not_ready(connection, user_id)
        if refusal is not None:
            return refusal
        if not await _is_connected(connection, user_id):
            return JSONResponse({"detail": NOT_CONNECTED}, status_code=CONFLICT)
        if await is_switched_on(connection, user_id, Feature.GOOGLE_SHEET_ENTRIES) == body.is_on:
            return SheetSwitchResponse(is_on=body.is_on, notice_version=NOTICE_VERSION)  # unchanged
        if not SWITCH_LIMIT.admit(user_id):
            return refused_read(RefusedError(RefusalReason.RATE_LIMITED))
        await _forget_entries_write(connection, user_id)
        if body.is_on:
            await make_due(connection, user_id, now)
        else:
            stopped = await _stopped_entries(connection, services.master_key, user_id)
        choice = Choice(Feature.GOOGLE_SHEET_ENTRIES, body.is_on, body.notice_version, body.channel)
        await save_choice(connection, user_id, choice, now)
    if stopped is not None:
        await write_stopped_line(services.sheets, stopped, now)
    return SheetSwitchResponse(is_on=body.is_on, notice_version=NOTICE_VERSION)
