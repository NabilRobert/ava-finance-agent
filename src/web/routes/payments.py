"""The admin's Pembayaran section on the web (D136): Ava's admin payment routes, admin only.

GET  /api/admin/payments?view=&q=&before=                 waiting, ending or history
GET  /api/admin/payments/{request_id}/proofs/{proof_id}   one proof, opened as a receipt is
POST /api/admin/payments/{request_id}/approve             Setujui
POST /api/admin/payments/{request_id}/reject              Tolak, with the reason the person reads
POST /api/admin/payments/{request_id}/undo                Batalkan
POST /api/admin/payments/{request_id}/returned            Dikembalikan: only a note

Ava does the work and the checks (src/ava/api/payments_admin.py). These routes work while
plans are off, so the admin can check the bank details people will see before anyone can
pay. The list holds them, so Ava's no-store reaches the browser; the web never reads, keeps
or logs them.
"""

import uuid
from typing import Annotated, Final, Literal

from fastapi import APIRouter, Query, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from web.routes.business import admin_headers
from web.routes.plan import with_ava_cache_control
from web.routes.receipts import PASSED_HEADERS as FILE_HEADERS
from web.sessions import Change, Person, admin_only
from web.state import WebState, forwarded, web_state

router = APIRouter()
OK: Final = 200
MAX_SEARCH_CHARS: Final = 100  # as Ava's, which checks again
MAX_REJECT_REASON_CHARS: Final = 200  # as Ava's payment_tables, which checks again
PaymentView = Literal["waiting", "ending", "history"]
# The actions that need nothing but the request: Tolak has its own route, for its reason.
PlainAction = Literal["approve", "undo", "returned"]


class RejectChoice(BaseModel):
    reason: str = Field(min_length=1, max_length=MAX_REJECT_REASON_CHARS)


def _admin_path(request_id: uuid.UUID, rest: str) -> str:
    return f"/v1/admin/payments/{request_id}/{rest}"


async def _decided(state: WebState, path: str, body: dict[str, object] | None) -> JSONResponse:
    response = await state.ava.call("POST", path, body=body, extra_headers=admin_headers(state))
    return forwarded(response)


@router.get("/api/admin/payments")
async def payments(
    request: Request,
    person: Person,
    view: PaymentView = "waiting",
    q: Annotated[str, Query(max_length=MAX_SEARCH_CHARS)] = "",
    before: uuid.UUID | None = None,
) -> JSONResponse:
    admin_only(person)
    state = web_state(request)
    params: dict[str, str] = {"view": view, "q": q}
    if before is not None:
        params["before"] = str(before)
    response = await state.ava.call(
        "GET", "/v1/admin/payments", params=params, extra_headers=admin_headers(state)
    )
    return with_ava_cache_control(forwarded(response), dict(response.headers))


@router.get("/api/admin/payments/{request_id}/proofs/{proof_id}", response_model=None)
async def proof(
    request: Request, person: Person, request_id: uuid.UUID, proof_id: uuid.UUID
) -> Response:
    """Passed on with Ava's safe headers, as a receipt is: a photo opens in the page, a PDF
    only downloads, and neither can run a script."""
    admin_only(person)
    state = web_state(request)
    path = _admin_path(request_id, f"proofs/{proof_id}")
    answer = await state.ava.call("GET", path, extra_headers=admin_headers(state))
    if answer.status_code != OK:
        return forwarded(answer)
    headers = {name: answer.headers[name] for name in FILE_HEADERS if name in answer.headers}
    media_type = answer.headers.get("content-type", "application/octet-stream")
    return Response(answer.content, media_type=media_type, headers=headers)


@router.post("/api/admin/payments/{request_id}/reject")
async def reject(
    request: Request, person: Change, request_id: uuid.UUID, choice: RejectChoice
) -> JSONResponse:
    admin_only(person)
    body: dict[str, object] = {"reason": choice.reason}
    return await _decided(web_state(request), _admin_path(request_id, "reject"), body)


@router.post("/api/admin/payments/{request_id}/{action}")
async def decide(
    request: Request, person: Change, request_id: uuid.UUID, action: PlainAction
) -> JSONResponse:
    admin_only(person)
    return await _decided(web_state(request), _admin_path(request_id, action), None)
