"""What every route module of Ava's API shares: its state, the caller check, refusals as HTTP."""

import hmac
from dataclasses import dataclass
from typing import Annotated, Any

from fastapi import Header, HTTPException, Request
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncEngine

from ava.ask import AskServices
from ava.attach import AttachKeys
from ava.file_store import FileStore
from ava.metadata.vocabulary import RefusalReason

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


@dataclass(frozen=True)
class AvaState:
    engine: AsyncEngine
    keys: AttachKeys
    files: FileStore
    services: AskServices


def state_of(request: Request) -> AvaState:
    return request.app.state.ava


def result_response(body: dict[str, Any]) -> JSONResponse:
    reason = body.get("reason")
    status = REFUSAL_STATUS[RefusalReason(reason)] if reason else 200
    return JSONResponse(body, status_code=status)


def require_caller(state: AvaState, caller_key: str | None) -> None:
    if not hmac.compare_digest((caller_key or "").encode(), state.keys.caller_key.encode()):
        raise HTTPException(status_code=401, detail="missing or wrong X-Caller-Key")
