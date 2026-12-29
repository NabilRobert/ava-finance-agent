"""The Paket page's routes (D135): Ava's, for the signed-in person.

GET    /api/plan                        the plan today, what it has used, every plan (D129),
                                        and the reminder for the pop-up (D138)
POST   /api/plan/reminder-seen          the pop-up was closed: Ava stops offering it
GET    /api/plan/request                their newest request, and where to pay
POST   /api/plan/request                sign up: a plan and its months
DELETE /api/plan/request                cancel, until it is approved
POST   /api/plan/request/proofs         a proof of payment: one photo or PDF
POST   /api/plan/request/activation     Aktifkan: start the approved plan now
PUT    /api/plan/contact-number         the number the operator may reach them on (D153)
DELETE /api/plan/contact-number         take it back, while no paid plan needs it
GET    /api/plan/payments?before=       their own payments, newest first, a page at a time
GET    /api/plan/payments/{id}/proofs/{proof_id}   a proof they sent

Ava does the work and the checks (src/ava/api/payments.py): while plans are off it answers
404, and the page goes home. Answers that can hold the bank details are passed on with
Ava's own no-store, and the web never reads, keeps or logs them.
"""

import uuid
from datetime import date
from typing import Annotated, Final

from fastapi import APIRouter, File, Request, Response, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from ava.api.contact_number import ContactNumberBody
from ava.api.payments_models import SignUpBody
from ava.entries.files import MAX_FILE_BYTES
from ava.plans.reminder_kinds import ReminderKind
from ava_client import Upload
from web.sessions import Change, Person
from web.state import forwarded, passed_file, web_state

router = APIRouter()
# Ava's no-store reaches the browser, so neither it nor a proxy keeps the bank details.
PASSED_HEADERS: Final = ("cache-control",)


def _request_path(user_id: str, rest: str = "") -> str:
    return f"/v1/people/{user_id}/plan-request{rest}"


def with_ava_cache_control(answer: JSONResponse, headers: dict[str, str]) -> JSONResponse:
    """Ava's answer with its own Cache-Control, which `forwarded` drops."""
    for name in PASSED_HEADERS:
        if name in headers:
            answer.headers[name] = headers[name]
    return answer


async def _call(
    request: Request, method: str, path: str, body: dict[str, object] | None = None
) -> JSONResponse:
    response = await web_state(request).ava.call(method, path, body=body)
    return with_ava_cache_control(forwarded(response), dict(response.headers))


@router.get("/api/plan")
async def my_plan(request: Request, person: Person) -> JSONResponse:
    response = await web_state(request).ava.call(
        "GET", "/v1/plan", params={"user_id": person.user_id}
    )
    return forwarded(response)


class ReminderSeenBody(BaseModel):
    """Which reminder the pop-up showed, as GET /api/plan gave it; the person is the session's."""

    kind: ReminderKind
    ends_on: date


@router.post("/api/plan/reminder-seen")
async def close_reminder(request: Request, person: Change, seen: ReminderSeenBody) -> JSONResponse:
    body: dict[str, object] = {"user_id": person.user_id, **seen.model_dump(mode="json")}
    return forwarded(await web_state(request).ava.call("POST", "/v1/plan/reminder-seen", body=body))


@router.get("/api/plan/request")
async def my_request(request: Request, person: Person) -> JSONResponse:
    return await _call(request, "GET", _request_path(person.user_id))


@router.post("/api/plan/request")
async def sign_up(request: Request, person: Change, choice: SignUpBody) -> JSONResponse:
    """Ava's own body, so the web takes only the lengths Ava sells (SIGN_UP_MONTHS)."""
    body = choice.model_dump(mode="json")
    return await _call(request, "POST", _request_path(person.user_id), body)


@router.delete("/api/plan/request")
async def cancel(request: Request, person: Change) -> JSONResponse:
    return await _call(request, "DELETE", _request_path(person.user_id))


@router.post("/api/plan/request/proofs")
async def send_proof(
    request: Request, person: Change, file: Annotated[UploadFile, File()]
) -> JSONResponse:
    """Passed on as receipts are: one byte past the limit is enough for Ava to refuse it, so
    the rest is never read. Ava checks the file, shrinks a photo and seals it."""
    content = await file.read(MAX_FILE_BYTES + 1)
    upload = Upload(
        content, file.filename or "file", file.content_type or "application/octet-stream"
    )
    path = _request_path(person.user_id, "/proofs")
    return forwarded(await web_state(request).ava.send_file(path, upload))


@router.post("/api/plan/request/activation")
async def activate(request: Request, person: Change) -> JSONResponse:
    """The web's Aktifkan: always a null code. Typed digits are the chats' way, so a guess
    never passes here, and the page needs no code limit of its own."""
    path = _request_path(person.user_id, "/activation")
    return await _call(request, "POST", path, {"code": None})


def _number_path(user_id: str) -> str:
    return f"/v1/people/{user_id}/contact-number"


@router.put("/api/plan/contact-number")
async def save_contact_number(
    request: Request, person: Change, body: ContactNumberBody
) -> JSONResponse:
    return await _call(request, "PUT", _number_path(person.user_id), body.model_dump())


@router.delete("/api/plan/contact-number")
async def remove_contact_number(request: Request, person: Change) -> JSONResponse:
    return await _call(request, "DELETE", _number_path(person.user_id))


def _payments_path(user_id: str, rest: str = "") -> str:
    return f"/v1/people/{user_id}/plan-payments{rest}"


@router.get("/api/plan/payments")
async def my_payments(
    request: Request, person: Person, before: uuid.UUID | None = None
) -> JSONResponse:
    """Ava holds no bank details here, but passes no-store anyway: a payment is private."""
    params = {} if before is None else {"before": str(before)}
    path = _payments_path(person.user_id)
    response = await web_state(request).ava.call("GET", path, params=params)
    return with_ava_cache_control(forwarded(response), dict(response.headers))


@router.get("/api/plan/payments/{request_id}/proofs/{proof_id}", response_model=None)
async def my_proof(
    request: Request, person: Person, request_id: uuid.UUID, proof_id: uuid.UUID
) -> Response:
    """Ava checks it is this person's own; a photo opens in the page and a PDF downloads."""
    path = _payments_path(person.user_id, f"/{request_id}/proofs/{proof_id}")
    return passed_file(await web_state(request).ava.call("GET", path))
