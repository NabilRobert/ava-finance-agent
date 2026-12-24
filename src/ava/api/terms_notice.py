"""The routes `ava-bot tell-terms` calls, to tell people once in chat that the terms changed (D106).

GET  /v1/terms-notice/counts                how many are owed it, by chat and language (--dry-run)
POST /v1/terms-notice/whatsapp-queue        keep it for each WhatsApp-only person's next reply
POST /v1/terms-notice/runs                  start a run; 409 while another one runs
GET  /v1/terms-notice/due?run_id=&after=     a page of Telegram people owed it, after the last
PUT  /v1/terms-notice/runs/{run_id}         still held? renews it, before each send; 409 if not
DELETE /v1/terms-notice/runs/{run_id}        the run ended
POST /v1/people/{user_id}/terms-notice/told  the bot told them (or can't, ever): never again

Behind the caller key like every route. Who is owed it, and the text, live in
agreement/chat_notice.py; a WhatsApp-only person's notice comes out with their next reply
(api/whatsapp.py: notices).
"""

import uuid
from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel

from ava.agreement import Language
from ava.agreement.chat_notice import (
    TOLD_VERSION,
    counts,
    mark_told,
    notice_text,
    queue_whatsapp,
    telegram_due,
)
from ava.agreement.notice_runs import end_run, renew_run, start_run
from ava.api.shared import state_of

router = APIRouter()
NOT_FOUND = 404
CONFLICT = 409


class TermsNoticeCountsResponse(BaseModel):
    version: int  # the agreement version a run tells people about
    telegram: dict[Language, int]
    whatsapp: dict[Language, int]  # WhatsApp-only people, told with their next reply


class WhatsAppQueuedResponse(BaseModel):
    queued: int  # newly queued; 0 when a run has queued them already


class DueTermsNoticeResponse(BaseModel):
    user_id: uuid.UUID
    telegram_user_id: int
    language: Language
    text: str  # the whole message, the /terms link in it


class DueTermsNoticesResponse(BaseModel):
    people: list[DueTermsNoticeResponse]  # empty once everyone owed it is told


class TermsToldResponse(BaseModel):
    status: Literal["told"]


class TermsRunResponse(BaseModel):
    run_id: uuid.UUID  # sent with each page, and to end the run


class TermsRunEndedResponse(BaseModel):
    status: Literal["ended"]


@router.get("/v1/terms-notice/counts")
async def owed_counts(request: Request) -> TermsNoticeCountsResponse:
    async with state_of(request).engine.connect() as connection:
        owed = await counts(connection)
    return TermsNoticeCountsResponse(
        version=TOLD_VERSION, telegram=owed["telegram"], whatsapp=owed["whatsapp"]
    )


@router.post("/v1/terms-notice/whatsapp-queue")
async def queue_for_whatsapp(request: Request) -> WhatsAppQueuedResponse:
    async with state_of(request).engine.begin() as connection:
        queued = await queue_whatsapp(connection)
    return WhatsAppQueuedResponse(queued=queued)


@router.post("/v1/terms-notice/runs")
async def start(request: Request) -> TermsRunResponse:
    async with state_of(request).engine.begin() as connection:
        run_id = await start_run(connection, datetime.now(UTC))
    if run_id is None:
        raise HTTPException(status_code=CONFLICT, detail="another run is in progress")
    return TermsRunResponse(run_id=run_id)


class TermsRunHeldResponse(BaseModel):
    status: Literal["held"]


@router.put("/v1/terms-notice/runs/{run_id}")
async def renew(request: Request, run_id: uuid.UUID) -> TermsRunHeldResponse:
    """The run still holds the lock, renewed; 409 once another run took over."""
    async with state_of(request).engine.begin() as connection:
        if not await renew_run(connection, run_id, datetime.now(UTC)):
            raise HTTPException(status_code=CONFLICT, detail="this run no longer holds the lock")
    return TermsRunHeldResponse(status="held")


@router.delete("/v1/terms-notice/runs/{run_id}")
async def end(request: Request, run_id: uuid.UUID) -> TermsRunEndedResponse:
    async with state_of(request).engine.begin() as connection:
        await end_run(connection, run_id)
    return TermsRunEndedResponse(status="ended")


@router.get("/v1/terms-notice/due")
async def due(
    request: Request,
    run_id: Annotated[uuid.UUID, Query()],
    after: Annotated[uuid.UUID | None, Query()] = None,  # the last user id of the page before
) -> DueTermsNoticesResponse:
    """A page for the run holding the row; 409 once it doesn't (another run took over)."""
    state = state_of(request)
    async with state.engine.begin() as connection:
        if not await renew_run(connection, run_id, datetime.now(UTC)):
            raise HTTPException(status_code=CONFLICT, detail="this run no longer holds the lock")
        people = await telegram_due(connection, after)
    return DueTermsNoticesResponse(
        people=[
            DueTermsNoticeResponse(
                user_id=person.user_id,
                telegram_user_id=person.telegram_user_id,
                language=person.language,
                text=notice_text(person.language, state.web_url),
            )
            for person in people
        ]
    )


@router.post("/v1/people/{user_id}/terms-notice/told")
async def told(request: Request, user_id: uuid.UUID) -> TermsToldResponse:
    async with state_of(request).engine.begin() as connection:
        is_marked = await mark_told(connection, user_id)
    if not is_marked:
        raise HTTPException(status_code=NOT_FOUND, detail="no Ava user with this id")
    return TermsToldResponse(status="told")
