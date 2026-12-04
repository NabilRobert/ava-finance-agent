"""Ava's HTTP API: the one contract Project 9 calls (D1).

    POST   /v1/attachments                         attach a file to an entry
    POST   /v1/deletions                           an owner asks to be deleted
    DELETE /v1/deletions/{owner_kind}/{owner_id}   undo it during the grace period

The caller's key travels in `X-Caller-Key` and the idempotency key in
`Idempotency-Key` (G1). A missing key is a recorded refusal, not a
validation error, so refusals can be counted by reason.
"""

import hmac
import uuid
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import UTC, date, datetime
from typing import Annotated, Any

from fastapi import FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from ava.attach import AttachKeys, AttachRequest, attach
from ava.deletion import cancel_deletion, request_deletion
from ava.files import MAX_FILE_BYTES
from ava.gates import Admission, Transaction
from ava.metadata.records import Owner
from ava.metadata.vocabulary import DocumentType, OwnerKind, RefusalReason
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
}


class AttachForm(BaseModel):
    user_id: uuid.UUID
    business_id: uuid.UUID | None = None
    document_type: DocumentType
    entry_id: uuid.UUID | None = None
    transaction_name: str | None = None
    amount_minor: int | None = None
    currency: str | None = None
    occurred_on: date


class DeletionRequest(BaseModel):
    owner_kind: OwnerKind
    owner_id: uuid.UUID


def _result(body: dict[str, Any]) -> JSONResponse:
    reason = body.get("reason")
    status = REFUSAL_STATUS[RefusalReason(reason)] if reason else 200
    return JSONResponse(body, status_code=status)


def create_app(settings: AvaSettings, engine: AsyncEngine | None = None) -> FastAPI:
    keys = AttachKeys(
        settings.require(settings.caller_key, "AVA_CALLER_KEY"), settings.master_key_bytes()
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
        if engine is not None:  # a test passed its own
            yield
            return
        app.state.engine = create_async_engine(
            settings.require(settings.app_database_url, "AVA_APP_DATABASE_URL")
        )
        yield
        await app.state.engine.dispose()

    app = FastAPI(title="Ava", lifespan=lifespan)
    app.state.engine = engine

    def require_caller(caller_key: str | None) -> None:
        if not hmac.compare_digest((caller_key or "").encode(), keys.caller_key.encode()):
            raise HTTPException(status_code=401, detail="missing or wrong X-Caller-Key")

    @app.post("/v1/attachments")
    async def attach_file(
        form: Annotated[AttachForm, Form()],
        file: Annotated[UploadFile, File()],
        x_caller_key: Annotated[str | None, Header()] = None,
        idempotency_key: Annotated[str | None, Header()] = None,
    ) -> JSONResponse:
        # Read one byte past the limit, so an oversized upload is refused without reading it all.
        content = await file.read(MAX_FILE_BYTES + 1)
        transaction = Transaction(
            form.entry_id, form.transaction_name, form.amount_minor, form.currency
        )
        admission = Admission(
            x_caller_key, idempotency_key, form.user_id, form.business_id, transaction
        )
        request = AttachRequest(admission, form.document_type, form.occurred_on, content)
        return _result(await attach(app.state.engine, request, keys))

    @app.post("/v1/deletions")
    async def ask_for_deletion(
        body: DeletionRequest, x_caller_key: Annotated[str | None, Header()] = None
    ) -> dict[str, str]:
        require_caller(x_caller_key)
        async with app.state.engine.begin() as connection:
            deadline = await request_deletion(
                connection, Owner(kind=body.owner_kind, owner_id=body.owner_id), datetime.now(UTC)
            )
        return {"status": "pending", "delete_after": deadline.isoformat()}

    @app.delete("/v1/deletions/{owner_kind}/{owner_id}")
    async def undo_deletion(
        owner_kind: OwnerKind,
        owner_id: uuid.UUID,
        x_caller_key: Annotated[str | None, Header()] = None,
    ) -> dict[str, str]:
        require_caller(x_caller_key)
        async with app.state.engine.begin() as connection:
            cancelled = await cancel_deletion(connection, Owner(kind=owner_kind, owner_id=owner_id))
        if not cancelled:
            raise HTTPException(status_code=404, detail="no deletion is pending for this owner")
        return {"status": "cancelled"}

    return app
