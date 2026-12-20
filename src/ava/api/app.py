"""Ava's HTTP API: the one back end its front ends call (D19).

    POST   /v1/questions                           ask; the answer streams as JSON lines
                                                   (with a `channel`, in the Ask thread, D37)
    POST   /v1/deletions                           an owner asks to be deleted
    GET    /v1/deletions/{owner_kind}/{owner_id}   whether one is pending, and until when
    DELETE /v1/deletions/{owner_kind}/{owner_id}   undo it during the grace period
    POST   /v1/people/telegram                     the user for a Telegram account (D21)
    GET    /v1/people/telegram/{telegram_user_id}  the same, without registering anyone

The entries' routes are in api/entries.py, attaching, opening and deleting receipts in
api/receipts.py, businesses and approvals in api/people.py, and the admin's activity
dashboard in api/activity.py, the Ask conversation's thread in api/chat.py, the
user agreement in api/agreement.py, and a person's home currency in api/currency.py.

The callers are Ava's own front ends, the Telegram bot and the web back end
(D19, D22). The caller's key travels in `X-Caller-Key` and the idempotency key in
`Idempotency-Key` (G1). A missing key is a recorded refusal, not a
validation error, so refusals can be counted by reason.
"""

import json
import logging
import uuid
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Path, Request
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncEngine

from ava.agreement.acceptance import has_accepted
from ava.agreement.registration import Acceptance, StaleAgreementError, person_with_agreement
from ava.api.account import router as account_router
from ava.api.account_email import router as account_email_router
from ava.api.activity import router as activity_router
from ava.api.agreement import router as agreement_router
from ava.api.agreement import stale_agreement
from ava.api.assets import router as assets_router
from ava.api.categories import router as categories_router
from ava.api.chat import kept_answer, recall_for
from ava.api.chat import router as chat_router
from ava.api.chat_connect import router as chat_connect_router
from ava.api.currency import router as currency_router
from ava.api.email import router as email_router
from ava.api.entries import router as entries_router
from ava.api.entry_fixes import router as entry_fixes_router
from ava.api.entry_totals import router as entry_totals_router
from ava.api.exports import router as exports_router
from ava.api.feedback import router as feedback_router
from ava.api.health import router as health_router
from ava.api.holding_deletion import router as holding_deletion_router
from ava.api.holding_edits import router as holding_edits_router
from ava.api.holding_kinds import router as holding_kinds_router
from ava.api.holdings import router as holdings_router
from ava.api.people import admin_router
from ava.api.people import router as people_router
from ava.api.people_list import router as people_list_router
from ava.api.people_models import (
    DeletionCancelledResponse,
    DeletionRequestedResponse,
    FoundPersonResponse,
    PendingDeletionResponse,
    TelegramPersonResponse,
)
from ava.api.problems import answer_problems
from ava.api.receipts import router as receipts_router
from ava.api.saved_entries import router as saved_entries_router
from ava.api.setup import router as setup_router
from ava.api.shared import (
    AvaState,
    CallerKey,
    IdempotencyKey,
    Operator,
    caller_only,
    result_response,
    state_of,
)
from ava.api.sheet import router as sheet_router
from ava.api.sheet_entries import router as sheet_entries_router
from ava.api.sheet_manage import router as sheet_manage_router
from ava.api.signin import router as signin_router
from ava.api.summaries import router as summaries_router
from ava.api.whatsapp import router as whatsapp_router
from ava.ask.answer import AskServices, Question, answer_stream, prepare
from ava.ask.chat import Thread
from ava.ask.judge import finish_judging
from ava.ask.models import build_ask_services
from ava.ask.record import ErrorEvent
from ava.content.chat_tables import ChatChannel
from ava.deletion.owners import cancel_deletion, owner_exists, pending_deadline, request_deletion
from ava.engines import make_engine
from ava.entries.attach import AttachKeys
from ava.entries.file_store import FileStore
from ava.fields import BIGINT_MAX, PersonName, TelegramUserId, Username
from ava.gates import Admission
from ava.metadata.records import Owner
from ava.metadata.vocabulary import AgreementChannel, OwnerKind
from ava.people.approvals import TelegramPerson, find_telegram_user
from ava.people.setup import setup_state
from ava.request_fields import QuestionFields
from ava.settings import AvaSettings
from ava.sheet.queue import queue_running
from ava.sheet.services import sheet_services
from ava.signin.resend_sender import sender_from
from ava.signin.web_sessions import refuse_ended_sessions
from ava.telemetry import FASTAPI_OWN_TELEMETRY_OFF, database_check, heartbeat, instrument_app
from ava.upload_limit import refuse_oversized_uploads

router = APIRouter()
log = logging.getLogger(__name__)


class QuestionBody(QuestionFields):
    user_id: uuid.UUID
    channel: ChatChannel | None = None  # where the person asked; None: one-shot, not kept


class TelegramPersonBody(BaseModel):
    telegram_user_id: TelegramUserId
    display_name: PersonName
    username: Username | None = None
    # Set when the person has just tapped Accept on this version of the agreement (D35).
    accepted_version: int | None = Field(default=None, gt=0)
    channel: AgreementChannel = AgreementChannel.BOT
    # Telegram's language for the person, kept for messages sent at night (D42).
    language: Literal["en", "id", "ja"] | None = None


class DeletionRequest(BaseModel):
    owner_kind: OwnerKind
    owner_id: uuid.UUID


@router.post("/v1/questions", response_model=None)
async def ask_question(
    request: Request,
    body: QuestionBody,
    caller_key: CallerKey = None,
    idempotency_key: IdempotencyKey = None,
) -> JSONResponse | StreamingResponse:
    state = state_of(request)
    admission = Admission(caller_key, idempotency_key, body.user_id, body.business_id)
    thread = Thread(body.user_id, body.business_id)
    recall = recall_for(state, thread) if body.channel else None
    question = Question(admission, body.question, recall)
    prepared = await prepare(state.engine, question, state.services)
    if isinstance(prepared, dict):
        return result_response(prepared)
    events = answer_stream(state.engine, prepared, state.services, body.question)
    if body.channel:
        events = kept_answer(events, state, thread, body.channel, body.question)

    async def json_lines() -> AsyncGenerator[str]:
        try:
            async for event in events:
                yield json.dumps(event, default=str) + "\n"
        except Exception as error:
            # A database error mid-answer: say so rather than cut the stream off. The request
            # row it couldn't close is closed by the nightly purge (retention.py). Only the
            # error's type is logged: its text can hold the person's data.
            log.warning("an answer's stream broke: %s", type(error).__name__)
            request_id = str(prepared.deps.recorder.request_id)
            failure: ErrorEvent = {"type": "error", "request_id": request_id}
            yield json.dumps(failure) + "\n"

    return StreamingResponse(json_lines(), media_type="application/x-ndjson")


@router.post("/v1/deletions")
async def ask_for_deletion(request: Request, body: DeletionRequest) -> DeletionRequestedResponse:
    state = state_of(request)
    async with state.engine.begin() as connection:
        owner = Owner(kind=body.owner_kind, owner_id=body.owner_id)
        if not await owner_exists(connection, owner):
            raise HTTPException(status_code=404, detail="no such owner to delete")
        deadline = await request_deletion(connection, owner, datetime.now(UTC))
    return DeletionRequestedResponse(status="pending", delete_after=deadline.isoformat())


@router.get("/v1/deletions/{owner_kind}/{owner_id}")
async def pending_deletion(
    request: Request, owner_kind: OwnerKind, owner_id: uuid.UUID
) -> PendingDeletionResponse:
    """The deadline of a pending deletion, or null: the web shows it on Account."""
    state = state_of(request)
    async with state.engine.connect() as connection:
        deadline = await pending_deadline(connection, Owner(kind=owner_kind, owner_id=owner_id))
    return PendingDeletionResponse(delete_after=deadline.isoformat() if deadline else None)


@router.delete("/v1/deletions/{owner_kind}/{owner_id}")
async def undo_deletion(
    request: Request, owner_kind: OwnerKind, owner_id: uuid.UUID
) -> DeletionCancelledResponse:
    state = state_of(request)
    async with state.engine.begin() as connection:
        cancelled = await cancel_deletion(connection, Owner(kind=owner_kind, owner_id=owner_id))
    if not cancelled:
        raise HTTPException(status_code=404, detail="no deletion is pending for this owner")
    return DeletionCancelledResponse(status="cancelled")


@router.post(
    "/v1/people/telegram",
    response_model=TelegramPersonResponse,
    # Someone blocked or not yet registered gets no setup fields, as before.
    response_model_exclude_unset=True,
)
async def person_for_telegram(request: Request, body: TelegramPersonBody) -> TelegramPersonResponse:
    """Registered only with an acceptance (D35); pending until Arthur approves (D23).

    `is_new` tells the front end to notify him.
    """
    state = state_of(request)
    person = TelegramPerson(body.telegram_user_id, body.display_name, body.username, body.language)
    acceptance = (
        None if body.accepted_version is None else Acceptance(body.accepted_version, body.channel)
    )
    try:
        async with state.engine.begin() as connection:
            now, key = datetime.now(UTC), state.keys.master_key
            found = await person_with_agreement(connection, person, acceptance, now, key)
    except StaleAgreementError:
        raise stale_agreement() from None
    return TelegramPersonResponse.model_validate(found)


@router.get("/v1/people/telegram/{telegram_user_id}")
async def find_person(
    request: Request,
    telegram_user_id: Annotated[int, Path(gt=0, le=BIGINT_MAX)],
) -> FoundPersonResponse:
    """For the web, which asks on every visit whether its signed-in person is let in yet."""
    state = state_of(request)
    async with state.engine.connect() as connection:
        found = await find_telegram_user(connection, telegram_user_id)
        if found is None:
            raise HTTPException(status_code=404, detail="no Ava user for this Telegram account")
        needs_agreement = not await has_accepted(connection, found.user_id)
        setup = await setup_state(connection, found.user_id)
    return FoundPersonResponse(
        user_id=str(found.user_id),
        status=found.status.value,
        display_name=found.display_name,
        username=found.username,
        needs_agreement=needs_agreement,
        needs_setup=setup["needs_setup"],
        chosen_language=setup["chosen_language"],
    )


ROUTERS = (
    router,
    entries_router,
    entry_totals_router,
    saved_entries_router,
    categories_router,
    receipts_router,
    exports_router,
    people_router,
    people_list_router,
    admin_router,
    activity_router,
    entry_fixes_router,
    signin_router,
    email_router,
    account_email_router,
    account_router,
    chat_connect_router,
    chat_router,
    agreement_router,
    currency_router,
    summaries_router,
    setup_router,
    feedback_router,
    assets_router,
    holdings_router,
    holding_deletion_router,
    holding_kinds_router,
    holding_edits_router,  # after deletion and kinds: neither is a holding id
    sheet_router,
    sheet_manage_router,
    sheet_entries_router,
    whatsapp_router,
)


def create_app(
    settings: AvaSettings,
    engine: AsyncEngine | None = None,
    ask_services: AskServices | None = None,
) -> FastAPI:
    """The app. Tests pass their own engine and model; otherwise both come from settings."""
    keys = AttachKeys(
        settings.require(settings.caller_key, "AVA_CALLER_KEY"), settings.master_key_bytes()
    )
    services = ask_services or build_ask_services(settings, keys.caller_key)
    own_engine = engine is None
    database = engine or make_engine(
        settings.require(settings.app_database_url, "AVA_APP_DATABASE_URL")
    )

    sheet = sheet_services(settings)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncGenerator[None]:
        # A heartbeat span every 15 minutes while Ava's database answers (ava/telemetry.py),
        # and the Google Sheet's write queue when a key is set (D62).
        async with heartbeat(database_check(database)), queue_running(database, sheet):
            yield
        await finish_judging()  # judgements still running need the database (D33)
        if own_engine:
            await database.dispose()

    # FastAPI's own tracing records paths with ids in them; TracingMiddleware records routes.
    app = FastAPI(title="Ava", lifespan=lifespan, telemetry=FASTAPI_OWN_TELEMETRY_OFF)
    instrument_app(app)
    app.state.ava = AvaState(
        database,
        keys,
        FileStore(settings.files_dir),
        services,
        settings.admin_key,
        Operator(settings.operator_name, settings.operator_contact),
        sheet,
        whatsapp_number=settings.whatsapp_number,
        email_sender=sender_from(settings),  # None until Resend's key and address are set (D86)
    )
    app.middleware("http")(refuse_oversized_uploads("/v1/attachments"))
    app.middleware("http")(refuse_ended_sessions(database))
    # Every router behind the caller's key, so a new route fails closed; /health alone is
    # open, for compose's healthcheck.
    for each in ROUTERS:
        app.include_router(each, dependencies=[Depends(caller_only)])
    app.include_router(health_router)
    answer_problems(app)
    return app
