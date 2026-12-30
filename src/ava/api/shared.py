"""What every route module of Ava's API shares: its state, the caller check, refusals as HTTP."""

import hashlib
import hmac
from dataclasses import dataclass, field
from datetime import date
from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from ava.ask.answer import AskServices
from ava.entries.attach import AttachKeys
from ava.entries.file_store import FileStore
from ava.metadata.vocabulary import RefusalReason
from ava.payments.setup import PaymentsSetup
from ava.request.fields import MAX_IDEMPOTENCY_KEY_CHARS
from ava.request.gates import Admission, RefusedError, Use, check_people
from ava.request.json_types import JsonBody, json_fields
from ava.settings import DEFAULT_WEB_URL
from ava.sheet.services import SheetServices
from ava.signin.email_sender import EmailSender
from pipeline.alerts import Alerts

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
    RefusalReason.TOO_MANY_FILES: 409,
    RefusalReason.RATE_LIMITED: 429,
    RefusalReason.DAILY_LIMIT: 429,
    RefusalReason.QUESTION_LIMIT: 429,  # the plan's questions are used (D129)
    RefusalReason.RECEIPT_LIMIT: 429,  # the plan's receipts for the month (D129)
    RefusalReason.INVITES_OFF: 403,  # a business made after plans started (D131)
    RefusalReason.AGREEMENT_NEEDED: 403,
    RefusalReason.UNSUPPORTED_LANGUAGE: 422,
    RefusalReason.ENTRY_NOT_FOUND: 404,
    RefusalReason.ASSETS_OFF: 403,
    RefusalReason.TOO_MANY_HOLDINGS: 409,
    RefusalReason.FROZEN: 403,
    RefusalReason.UNPAID: 403,  # frozen for not paying (D160)
}
SERVICE_UNAVAILABLE = 503
CallerKey = Annotated[str | None, Header(alias="X-Caller-Key")]
# The header as sent, for a client of Yosan's (the web) passing a browser's key on.
IdempotencyHeader = Annotated[
    str | None, Header(alias="Idempotency-Key", max_length=MAX_IDEMPOTENCY_KEY_CHARS)
]


async def _key_for_this_request(request: Request, key: IdempotencyHeader = None) -> str | None:
    """The key with what it was sent for: method, path, query and body. A repeat is the same
    request sent again and still gets the first result (I5); a key reused for a different
    request is a new request, never answered with another's result (a second holding saved
    under the first one's key was dropped without a word)."""
    if not key:
        return key
    sent = hashlib.sha256()
    for part in (request.method, request.url.path, request.url.query):
        sent.update(part.encode() + b"\n")
    sent.update(await _body_sent(request))
    return f"{key}\n{sent.hexdigest()}"


async def _body_sent(request: Request) -> bytes:
    """The body as bytes. An upload's form is already parsed and its stream used up, so it
    is its fields and each file's name and size, from the form Starlette keeps."""
    if not request.headers.get("content-type", "").startswith("multipart/form-data"):
        return await request.body()  # kept by Starlette, so the route still reads it
    fields: list[str] = []
    for name, value in (await request.form()).multi_items():
        if isinstance(value, str):
            fields.append(f"{name}={value}")
        else:
            fields.append(f"{name}:{value.filename}:{value.size}")
    return "\n".join(sorted(fields)).encode()


IdempotencyKey = Annotated[str | None, Depends(_key_for_this_request)]
AdminKey = Annotated[str | None, Header(alias="X-Admin-Key")]


@dataclass(frozen=True)
class Operator:
    """Who the agreement names as responsible for the data (D35); from the server's settings."""

    name: str | None
    contact: str | None


@dataclass(frozen=True)
class ReportsSetup:
    """What reports need while REPORTS_ON is on (D98): the version stamped on each one, and
    where the admin's alert goes."""

    app_version: str
    alerts: Alerts


@dataclass(frozen=True)
class AvaState:
    engine: AsyncEngine
    keys: AttachKeys
    files: FileStore
    services: AskServices
    admin_key: str | None = None  # None: the approval routes are off
    operator: Operator = field(default_factory=lambda: Operator(None, None))
    sheet: SheetServices | None = None  # None: no Google key, so no sheet (D62)
    email_sender: EmailSender | None = None  # None: no sending domain yet (D74)
    whatsapp_number: str | None = None  # None: WhatsApp is off (D70)
    is_web_signup_on: bool = False  # WEB_SIGNUP_ON: an email on no account may open one (D94)
    reports: ReportsSetup | None = None  # None: REPORTS_ON is off, so reports don't exist (D98)
    # Plans' start day and the account to pay to (D133); by default plans are off.
    payments: PaymentsSetup = field(default_factory=PaymentsSetup)
    web_url: str = DEFAULT_WEB_URL  # AVA_WEB_URL, for links Ava writes into a chat (D106)


def state_of(request: Request) -> AvaState:
    return request.app.state.ava


def result_response(body: JsonBody) -> JSONResponse:
    fields = json_fields(body)
    if fields.get("status") == "failed":  # broke on Ava's side (recorded.failed)
        return JSONResponse(fields, status_code=SERVICE_UNAVAILABLE)
    reason = fields.get("reason")
    status = REFUSAL_STATUS[RefusalReason(reason)] if reason else 200
    return JSONResponse(fields, status_code=status)


def caller_only(request: Request, caller_key: CallerKey = None) -> None:
    """The caller's secret, on every route but /health. create_app sets it on each router as
    it includes it, so a route added later is covered without a line of its own."""
    if not hmac.compare_digest(
        (caller_key or "").encode(), state_of(request).keys.caller_key.encode()
    ):
        raise HTTPException(status_code=401, detail="missing or wrong X-Caller-Key")


def require_admin(state: AvaState, admin_key: str | None) -> None:
    if state.admin_key is None:
        raise HTTPException(
            status_code=503, detail="AVA_ADMIN_KEY is not set: add it to .env to approve people"
        )
    if not hmac.compare_digest((admin_key or "").encode(), state.admin_key.encode()):
        raise HTTPException(status_code=401, detail="missing or wrong X-Admin-Key")


def plans_start_of(request: Request) -> date | None:
    """The plans' start (AVA_PLANS_START_ON) the gates need; None while plans are off."""
    return state_of(request).services.plans_start_on


async def refusal_of(
    connection: AsyncConnection, admission: Admission, use: Use, *, starts_on: date | None
) -> JSONResponse | None:
    """G3 and G4 outside admit(), as the refusal to return; None when the person may go on.
    `use` says what the route does with their data, for the Freeze (gates.py: Use).

    These record no request, so a refusal here isn't counted as a refused request.
    """
    try:
        await check_people(connection, admission, use, starts_on=starts_on)
    except RefusedError as refusal:
        return refused_read(refusal)
    return None


def refused_read(refusal: RefusedError) -> JSONResponse:
    return JSONResponse(
        {"status": "refused", "reason": refusal.reason.value, **refusal.unpaid_fields()},
        status_code=REFUSAL_STATUS[refusal.reason],
    )
