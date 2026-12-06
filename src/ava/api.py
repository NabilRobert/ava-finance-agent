"""Ava's HTTP API: the one back end its front ends call (D19).

    POST   /v1/attachments                         attach a file to an entry
    POST   /v1/questions                           ask; the answer streams as JSON lines
                                                   (with a `channel`, in the Ask thread, D37)
    POST   /v1/deletions                           an owner asks to be deleted
    DELETE /v1/deletions/{owner_kind}/{owner_id}   undo it during the grace period
    POST   /v1/people/telegram                     the user for a Telegram account (D21)
    GET    /v1/people/telegram/{telegram_user_id}  the same, without registering anyone

The entries' routes are in api_entries.py, opening and deleting receipts in
api_receipts.py, businesses and approvals in api_people.py, and the admin's activity
dashboard in api_activity.py, the Ask conversation's thread in api_chat.py, the
user agreement in api_agreement.py, and a person's home currency in api_currency.py.

The callers are Ava's own front ends, the Telegram bot and the web back end
(D19, D22). The caller's key travels in `X-Caller-Key` and the idempotency key in
`Idempotency-Key` (G1). A missing key is a recorded refusal, not a
validation error, so refusals can be counted by reason.
"""

import json
import uuid
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import UTC, date, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from ava.agreement.acceptance import has_accepted
from ava.agreement.registration import Acceptance, StaleAgreementError, person_with_agreement
from ava.api_activity import router as activity_router
from ava.api_agreement import router as agreement_router
from ava.api_agreement import stale_agreement
from ava.api_chat import kept_answer, recall_for
from ava.api_chat import router as chat_router
from ava.api_currency import router as currency_router
from ava.api_entries import router as entries_router
from ava.api_exports import router as exports_router
from ava.api_people import admin_router
from ava.api_people import router as people_router
from ava.api_receipts import router as receipts_router
from ava.api_saved_entries import router as saved_entries_router
from ava.api_shared import (
    AvaState,
    CallerKey,
    IdempotencyKey,
    Operator,
    require_caller,
    result_response,
    state_of,
)
from ava.api_signin import router as signin_router
from ava.api_summaries import router as summaries_router
from ava.approvals import TelegramPerson, find_telegram_user
from ava.ask import AskServices, Question, answer_stream, prepare
from ava.attach import AttachKeys, AttachRequest, attach
from ava.chat import Thread
from ava.content.chat_tables import ChatChannel
from ava.deletion import cancel_deletion, request_deletion
from ava.file_store import FileStore
from ava.files import MAX_FILE_BYTES
from ava.gates import Admission, Transaction
from ava.judge import finish_judging
from ava.metadata.records import Owner
from ava.metadata.vocabulary import AgreementChannel, DocumentType, OwnerKind
from ava.models import build_ask_services
from ava.settings import AvaSettings
from ava.telemetry import FASTAPI_OWN_TELEMETRY_OFF, database_check, heartbeat, instrument_app

router = APIRouter()


class AttachForm(BaseModel):
    user_id: uuid.UUID
    business_id: uuid.UUID | None = None
    document_type: DocumentType
    entry_id: uuid.UUID | None = None
    transaction_name: str | None = None
    amount_minor: int | None = None
    currency: str | None = None
    occurred_on: date


class QuestionBody(BaseModel):
    user_id: uuid.UUID
    business_id: uuid.UUID | None = None
    question: str = Field(min_length=1, max_length=2000)
    channel: ChatChannel | None = None  # where the person asked; None: one-shot, not kept


class TelegramPersonBody(BaseModel):
    telegram_user_id: int = Field(gt=0)
    display_name: str = Field(min_length=1, max_length=200)
    username: str | None = Field(default=None, max_length=64)
    # Set when the person has just tapped Accept on this version of the agreement (D35).
    accepted_version: int | None = Field(default=None, gt=0)
    channel: AgreementChannel = AgreementChannel.BOT
    # Telegram's language for the person, kept for messages sent at night (D42).
    language: Literal["en", "id", "ja"] | None = None


class DeletionRequest(BaseModel):
    owner_kind: OwnerKind
    owner_id: uuid.UUID


@router.post("/v1/attachments")
async def attach_file(
    request: Request,
    form: Annotated[AttachForm, Form()],
    file: Annotated[UploadFile, File()],
    caller_key: CallerKey = None,
    idempotency_key: IdempotencyKey = None,
) -> JSONResponse:
    state = state_of(request)
    # Read one byte past the limit, so an oversized upload is refused without reading it all.
    content = await file.read(MAX_FILE_BYTES + 1)
    transaction = Transaction(
        form.entry_id, form.transaction_name, form.amount_minor, form.currency
    )
    admission = Admission(caller_key, idempotency_key, form.user_id, form.business_id, transaction)
    attach_request = AttachRequest(admission, form.document_type, form.occurred_on, content)
    return result_response(await attach(state.engine, attach_request, state.keys, state.files))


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
        async for event in events:
            yield json.dumps(event, default=str) + "\n"

    return StreamingResponse(json_lines(), media_type="application/x-ndjson")


@router.post("/v1/deletions")
async def ask_for_deletion(
    request: Request, body: DeletionRequest, caller_key: CallerKey = None
) -> dict[str, str]:
    state = state_of(request)
    require_caller(state, caller_key)
    async with state.engine.begin() as connection:
        owner = Owner(kind=body.owner_kind, owner_id=body.owner_id)
        deadline = await request_deletion(connection, owner, datetime.now(UTC))
    return {"status": "pending", "delete_after": deadline.isoformat()}


@router.delete("/v1/deletions/{owner_kind}/{owner_id}")
async def undo_deletion(
    request: Request, owner_kind: OwnerKind, owner_id: uuid.UUID, caller_key: CallerKey = None
) -> dict[str, str]:
    state = state_of(request)
    require_caller(state, caller_key)
    async with state.engine.begin() as connection:
        cancelled = await cancel_deletion(connection, Owner(kind=owner_kind, owner_id=owner_id))
    if not cancelled:
        raise HTTPException(status_code=404, detail="no deletion is pending for this owner")
    return {"status": "cancelled"}


@router.post("/v1/people/telegram")
async def person_for_telegram(
    request: Request, body: TelegramPersonBody, caller_key: CallerKey = None
) -> dict[str, object]:
    """Registered only with an acceptance (D35); pending until Arthur approves (D23).

    `is_new` tells the front end to notify him.
    """
    state = state_of(request)
    require_caller(state, caller_key)
    person = TelegramPerson(body.telegram_user_id, body.display_name, body.username, body.language)
    acceptance = (
        None if body.accepted_version is None else Acceptance(body.accepted_version, body.channel)
    )
    try:
        async with state.engine.begin() as connection:
            return await person_with_agreement(connection, person, acceptance, datetime.now(UTC))
    except StaleAgreementError:
        raise stale_agreement() from None


@router.get("/v1/people/telegram/{telegram_user_id}")
async def find_person(
    request: Request, telegram_user_id: int, caller_key: CallerKey = None
) -> dict[str, object]:
    """For the web, which asks on every visit whether its signed-in person is let in yet."""
    state = state_of(request)
    require_caller(state, caller_key)
    async with state.engine.connect() as connection:
        found = await find_telegram_user(connection, telegram_user_id)
        if found is None:
            raise HTTPException(status_code=404, detail="no Ava user for this Telegram account")
        needs_agreement = not await has_accepted(connection, found.user_id)
    return {
        "user_id": str(found.user_id),
        "status": found.status.value,
        "display_name": found.display_name,
        "username": found.username,
        "needs_agreement": needs_agreement,
    }


ROUTERS = (
    router,
    entries_router,
    saved_entries_router,
    receipts_router,
    exports_router,
    people_router,
    admin_router,
    activity_router,
    signin_router,
    chat_router,
    agreement_router,
    currency_router,
    summaries_router,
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
    database = engine or create_async_engine(
        settings.require(settings.app_database_url, "AVA_APP_DATABASE_URL")
    )

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncGenerator[None]:
        # A heartbeat span every 15 minutes while Ava's database answers (ava/telemetry.py).
        async with heartbeat(database_check(database)):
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
    )
    for each in ROUTERS:
        app.include_router(each)
    return app
