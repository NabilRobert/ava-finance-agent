"""Switching assets on and off (D51, AS16), for the bot and the web.

GET  /v1/assets/notice?language=id    the current notice's version and its text
GET  /v1/people/{user_id}/assets      whether the person has assets switched on, and when and
                                      where (web or bot) they last chose
POST /v1/people/{user_id}/assets      their choice: on (having seen the current notice), or off

Each choice is a new feature_choices row with the notice's version, the channel and the
time; the newest row is the setting. These are reads and settings, not requests: the
people gates (G3, G4) apply, and nothing is recorded in the metadata. Switching off keeps
the holdings hidden; deleting them is its own five steps (D57).
"""

import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from ava.agreement import Language
from ava.api.shared import CallerKey, plans_start_of, refusal_of, state_of
from ava.content.asset_tables import feature_choices
from ava.holdings.deletion import cancel_deletion
from ava.holdings.worth_store import newest_choice
from ava.metadata.vocabulary import AgreementChannel, Feature
from ava.notices.assets import NOTICE_VERSION, notice_text
from ava.request.fields import NoticeVersion
from ava.request.gates import Admission
from ava.sheet.stopped import StoppedSheet, write_stopped_line
from ava.sheet.switch_off import switch_sheet_off_with_assets

router = APIRouter()
STALE_NOTICE = 409


class AssetsNoticeResponse(BaseModel):
    """GET /v1/assets/notice: the current assets notice in one language."""

    version: int
    language: Language
    text: str  # Markdown


class AssetsChoiceResponse(BaseModel):
    """GET /v1/people/{id}/assets: whether assets are on, and the person's last choice."""

    is_on: bool
    notice_version: int  # the current notice's: switching on must name it
    chosen_at: str | None  # ISO time in UTC; None when they never chose
    channel: AgreementChannel | None  # where they chose; None when they never chose


class AssetsChosenResponse(BaseModel):
    """POST /v1/people/{id}/assets: the choice as kept."""

    is_on: bool
    notice_version: int


class ChoiceBody(BaseModel):
    is_on: bool
    notice_version: NoticeVersion
    channel: AgreementChannel


@router.get("/v1/assets/notice")
async def current_notice(
    language: Annotated[Language, Query()] = "id",
) -> AssetsNoticeResponse:
    return AssetsNoticeResponse(
        version=NOTICE_VERSION, language=language, text=notice_text(language)
    )


@router.get("/v1/people/{user_id}/assets", response_model=AssetsChoiceResponse)
async def read_choice(
    request: Request, user_id: uuid.UUID, caller_key: CallerKey = None
) -> AssetsChoiceResponse | JSONResponse:
    state = state_of(request)
    async with state.engine.begin() as connection:
        refusal = await refusal_of(
            connection,
            Admission(caller_key, None, user_id, None),
            "read",
            starts_on=plans_start_of(request),
        )
        if refusal is not None:
            return refusal
        newest = await newest_choice(connection, user_id, Feature.ASSETS)
    if newest is None:  # never chosen: off, and nothing to say when or where
        return AssetsChoiceResponse(
            is_on=False, notice_version=NOTICE_VERSION, chosen_at=None, channel=None
        )
    return AssetsChoiceResponse(
        is_on=bool(newest["is_on"]),
        notice_version=NOTICE_VERSION,
        chosen_at=newest["chosen_at"].astimezone(UTC).isoformat(),
        channel=AgreementChannel(newest["channel"]),
    )


@router.post("/v1/people/{user_id}/assets", response_model=AssetsChosenResponse)
async def record_choice(
    request: Request, user_id: uuid.UUID, body: ChoiceBody, caller_key: CallerKey = None
) -> AssetsChosenResponse | JSONResponse:
    """Nobody switches on under a notice they weren't shown: a stale version is refused."""
    if body.is_on and body.notice_version != NOTICE_VERSION:
        raise HTTPException(
            status_code=STALE_NOTICE,
            detail=f"the assets notice is now version {NOTICE_VERSION}: show it again",
        )
    state = state_of(request)
    stopped: StoppedSheet | None = None
    async with state.engine.begin() as connection:
        refusal = await refusal_of(
            connection,
            Admission(caller_key, None, user_id, None),
            "correct",
            starts_on=plans_start_of(request),
        )
        if refusal is not None:
            return refusal
        if body.is_on:
            # Back on during the grace: the pending deletion would take every holding,
            # the ones added from now on too, so switching on undoes it.
            await cancel_deletion(connection, user_id)
        else:  # the sheet needs assets on, so it goes off with them (design, section 4)
            stopped = await switch_sheet_off_with_assets(
                connection, state.sheet, user_id, body.channel
            )
        await connection.execute(
            feature_choices.insert().values(
                choice_id=uuid.uuid4(),
                user_id=user_id,
                feature=Feature.ASSETS,
                is_on=body.is_on,
                notice_version=body.notice_version,
                channel=body.channel,
                chosen_at=datetime.now(UTC),
            )
        )
    if state.sheet is not None and stopped is not None:
        await write_stopped_line(state.sheet.sheets, stopped, datetime.now(UTC))
    return AssetsChosenResponse(is_on=body.is_on, notice_version=NOTICE_VERSION)
