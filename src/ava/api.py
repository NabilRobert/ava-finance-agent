"""Ava's HTTP API: the one contract Project 9 calls (D1).

    POST   /v1/attachments                         attach a file to an entry
    POST   /v1/questions                           ask; the answer streams as JSON lines
    POST   /v1/deletions                           an owner asks to be deleted
    DELETE /v1/deletions/{owner_kind}/{owner_id}   undo it during the grace period
    POST   /v1/people/telegram                     the user for a Telegram account (D21)

The callers are Ava's own front ends, the Telegram bot and the web back end
(D19, D22). The caller's key travels in `X-Caller-Key` and the idempotency key in
`Idempotency-Key` (G1). A missing key is a recorded refusal, not a
validation error, so refusals can be counted by reason.
"""

import hmac
import json
import uuid
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Annotated, Any

from fastapi import APIRouter, FastAPI, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from ava.approvals import TelegramPerson, register_telegram_user
from ava.ask import AskServices, Question, answer_stream, prepare
from ava.attach import AttachKeys, AttachRequest, attach
from ava.deletion import cancel_deletion, request_deletion
from ava.file_store import FileStore
from ava.files import MAX_FILE_BYTES
from ava.gates import Admission, Transaction
from ava.metadata.records import Owner
from ava.metadata.vocabulary import DocumentType, OwnerKind, RefusalReason
from ava.models import build_ask_services
from ava.settings import AvaSettings

# How each refusal reads over HTTP.
REFUSAL_STATUS = {
    RefusalReason.MISSING_KEY: 401,
    RefusalReason.MISSING_TRANSACTION_FIELDS: 422,
    RefusalReason.UNKNOWN_USER: 404,
    RefusalReason.NOT_A_MEMBER: 403,
    RefusalReason.FILE_TOO_LARGE: 413,
    RefusalReason.UNSUPPORTED_FILE_TYPE: 415,
    RefusalReason.OVERLOADED: 503,
    RefusalReason.BUDGET_EXHAUSTED: 503,
    RefusalReason.AWAITING_APPROVAL: 403,
}
CallerKey = Annotated[str | None, Header(alias="X-Caller-Key")]
IdempotencyKey = Annotated[str | None, Header(alias="Idempotency-Key")]

router = APIRouter()


@dataclass(frozen=True)
class AvaState:
    engine: AsyncEngine
    keys: AttachKeys
    files: FileStore
    services: AskServices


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


class TelegramPersonBody(BaseModel):
    telegram_user_id: int = Field(gt=0)
    display_name: str = Field(min_length=1, max_length=200)
    username: str | None = Field(default=None, max_length=64)


class DeletionRequest(BaseModel):
    owner_kind: OwnerKind
    owner_id: uuid.UUID


def _state(request: Request) -> AvaState:
    return request.app.state.ava


def _result(body: dict[str, Any]) -> JSONResponse:
    reason = body.get("reason")
    status = REFUSAL_STATUS[RefusalReason(reason)] if reason else 200
    return JSONResponse(body, status_code=status)


def _require_caller(state: AvaState, caller_key: str | None) -> None:
    if not hmac.compare_digest((caller_key or "").encode(), state.keys.caller_key.encode()):
        raise HTTPException(status_code=401, detail="missing or wrong X-Caller-Key")


@router.post("/v1/attachments")
async def attach_file(
    request: Request,
    form: Annotated[AttachForm, Form()],
    file: Annotated[UploadFile, File()],
    caller_key: CallerKey = None,
    idempotency_key: IdempotencyKey = None,
) -> JSONResponse:
    state = _state(request)
    # Read one byte past the limit, so an oversized upload is refused without reading it all.
    content = await file.read(MAX_FILE_BYTES + 1)
    transaction = Transaction(
        form.entry_id, form.transaction_name, form.amount_minor, form.currency
    )
    admission = Admission(caller_key, idempotency_key, form.user_id, form.business_id, transaction)
    attach_request = AttachRequest(admission, form.document_type, form.occurred_on, content)
    return _result(await attach(state.engine, attach_request, state.keys, state.files))


@router.post("/v1/questions", response_model=None)
async def ask_question(
    request: Request,
    body: QuestionBody,
    caller_key: CallerKey = None,
    idempotency_key: IdempotencyKey = None,
) -> JSONResponse | StreamingResponse:
    state = _state(request)
    admission = Admission(caller_key, idempotency_key, body.user_id, body.business_id)
    prepared = await prepare(state.engine, Question(admission, body.question), state.services)
    if isinstance(prepared, dict):
        return _result(prepared)

    async def json_lines() -> AsyncGenerator[str]:
        async for event in answer_stream(state.engine, prepared, state.services, body.question):
            yield json.dumps(event, default=str) + "\n"

    return StreamingResponse(json_lines(), media_type="application/x-ndjson")


@router.post("/v1/deletions")
async def ask_for_deletion(
    request: Request, body: DeletionRequest, caller_key: CallerKey = None
) -> dict[str, str]:
    state = _state(request)
    _require_caller(state, caller_key)
    async with state.engine.begin() as connection:
        owner = Owner(kind=body.owner_kind, owner_id=body.owner_id)
        deadline = await request_deletion(connection, owner, datetime.now(UTC))
    return {"status": "pending", "delete_after": deadline.isoformat()}


@router.delete("/v1/deletions/{owner_kind}/{owner_id}")
async def undo_deletion(
    request: Request, owner_kind: OwnerKind, owner_id: uuid.UUID, caller_key: CallerKey = None
) -> dict[str, str]:
    state = _state(request)
    _require_caller(state, caller_key)
    async with state.engine.begin() as connection:
        cancelled = await cancel_deletion(connection, Owner(kind=owner_kind, owner_id=owner_id))
    if not cancelled:
        raise HTTPException(status_code=404, detail="no deletion is pending for this owner")
    return {"status": "cancelled"}


@router.post("/v1/people/telegram")
async def person_for_telegram(
    request: Request, body: TelegramPersonBody, caller_key: CallerKey = None
) -> dict[str, object]:
    """Pending until Arthur approves; `is_new` tells the bot to notify him (D23)."""
    state = _state(request)
    _require_caller(state, caller_key)
    person = TelegramPerson(body.telegram_user_id, body.display_name, body.username)
    async with state.engine.begin() as connection:
        registration = await register_telegram_user(connection, person, datetime.now(UTC))
    return {
        "user_id": str(registration.user_id),
        "status": registration.status.value,
        "is_new": registration.is_new,
    }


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
        yield
        if own_engine:
            await database.dispose()

    app = FastAPI(title="Ava", lifespan=lifespan)
    app.state.ava = AvaState(database, keys, FileStore(settings.files_dir), services)
    app.include_router(router)
    return app
