"""The Paket page's routes (D135): Ava's, for the signed-in person.

GET    /api/plan                        the plan today, what it has used, every plan (D129)
GET    /api/plan/request                their newest request, and where to pay
POST   /api/plan/request                sign up: a plan and its months
DELETE /api/plan/request                cancel, until it is approved
POST   /api/plan/request/proofs         a proof of payment: one photo or PDF
POST   /api/plan/request/activation     Aktifkan: start the approved plan now

Ava does the work and the checks (src/ava/api/payments.py): while plans are off it answers
404, and the page goes home. Answers that can hold the bank details are passed on with
Ava's own no-store, and the web never reads, keeps or logs them.
"""

from typing import Annotated, Final, Literal

from fastapi import APIRouter, File, Request, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from ava.entries.files import MAX_FILE_BYTES
from ava_client import Upload
from web.sessions import Change, Person
from web.state import forwarded, web_state

router = APIRouter()
MAX_MONTHS: Final = 12  # as Ava's SignUpBody, which checks again
# Ava's no-store reaches the browser, so neither it nor a proxy keeps the bank details.
PASSED_HEADERS: Final = ("cache-control",)


class SignUpChoice(BaseModel):
    plan: Literal["pribadi"]  # Gratis is nothing to sign up for
    months: int = Field(ge=1, le=MAX_MONTHS)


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


@router.get("/api/plan/request")
async def my_request(request: Request, person: Person) -> JSONResponse:
    return await _call(request, "GET", _request_path(person.user_id))


@router.post("/api/plan/request")
async def sign_up(request: Request, person: Change, choice: SignUpChoice) -> JSONResponse:
    return await _call(request, "POST", _request_path(person.user_id), choice.model_dump())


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
