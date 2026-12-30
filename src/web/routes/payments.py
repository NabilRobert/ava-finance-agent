"""The admin's Pembayaran section on the web (D136): Ava's admin payment routes, admin only.

GET  /api/admin/payments?view=&status=&when=&channel=&q=&before=   waiting, or all with filters
GET  /api/admin/payments/waiting-proofs                   how many proofs wait: the menu's count
GET  /api/admin/payments/income                           each month's payments and their sum
GET  /api/admin/payments/income.csv                       one line per payment, to download
GET  /api/admin/payments/{request_id}/proofs/{proof_id}   one proof, opened as a receipt is
POST /api/admin/payments/{request_id}/approve             Setujui
POST /api/admin/payments/{request_id}/reject              Tolak, with the reason the person reads
POST /api/admin/payments/{request_id}/undo                Batalkan
POST /api/admin/payments/{request_id}/returned            Dikembalikan, once

Ava does the work and the checks (src/ava/api/payments_admin.py). After each one the web tells
a Telegram person at once, in their language, as Freeze does (bot/telegram_plan_lines.py; a
return's words are both chats', in bot/plan_lines.py). Ava names nobody when there is nothing
new to tell, so a second Setujui tells no one twice. Someone on WhatsApp hears it with their
next reply. The code is the person's own (bugs 170, 176) and never goes to Telegram (D140): the
web blanks it in the answer the admin's browser gets.

These routes work while plans are off, so the admin can check the bank details people will
see before anyone can pay. The list holds them, so Ava's no-store reaches the browser; the
web never reads, keeps or logs them.
"""

import uuid
from datetime import datetime
from typing import Annotated, Final, Literal

from fastapi import APIRouter, Query, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from ava.agreement.chat_notice import language_of
from ava.api.payments_models import PaymentFilters
from ava.payments.admin_filters import admins_day
from ava_client.payments import DecisionJson
from bot.plan_chat import opened_text
from bot.plan_lines import returned_text
from bot.telegram_plan_lines import approved_text, rejected_text, undone_text
from web.routes.business import admin_headers
from web.routes.plan import with_ava_cache_control
from web.sessions import Change, Person, admin_only
from web.state import WebState, forwarded, passed_file, web_state

router = APIRouter()
MAX_REJECT_REASON_CHARS: Final = 200  # as Ava's payment_tables, which checks again
# The actions that need nothing but the request: Tolak has its own route, for its reason.
PlainAction = Literal["approve", "undo", "returned"]
Action = PlainAction | Literal["reject"]


class RejectChoice(BaseModel):
    reason: str = Field(min_length=1, max_length=MAX_REJECT_REASON_CHARS)


def _admin_path(request_id: uuid.UUID, rest: str) -> str:
    return f"/v1/admin/payments/{request_id}/{rest}"


def told_text(action: Action, decided: DecisionJson) -> str | None:
    """What the person reads after this action; None for a return with no day, which Ava never
    sends."""
    request, language = decided["request"], language_of(decided["language"])
    if decided["is_opened"]:  # the bot's own words for it, which it then doesn't send again
        return opened_text(language, request["first_day"], request["active_until"])
    if action == "approve":
        return approved_text(language, request["starts_by"], request["active_until"])
    if action == "reject":
        return rejected_text(language, decided["deleted_on"])
    if action == "undo":
        return undone_text(language, decided["deleted_on"])
    if request["returned_at"] is None:
        return None
    returned_on = admins_day(datetime.fromisoformat(request["returned_at"]))
    return returned_text(language, request["months"], returned_on.isoformat())


def without_code(decided: DecisionJson) -> DecisionJson:
    """The decision as the admin's browser gets it: the person's code blanked (bug 176)."""
    return {**decided, "request": {**decided["request"], "code": None}}


async def _decided(
    state: WebState, request_id: uuid.UUID, action: Action, body: dict[str, object] | None
) -> JSONResponse:
    path = _admin_path(request_id, action)
    response = await state.ava.call("POST", path, body=body, extra_headers=admin_headers(state))
    if not response.is_success:
        return forwarded(response)
    decided: DecisionJson = response.json()
    text = told_text(action, decided)
    telegram_user_id = decided["telegram_user_id"]
    if text is not None and telegram_user_id is not None:
        await state.tell_person(telegram_user_id, text)
    return JSONResponse(without_code(decided), status_code=response.status_code)


@router.get("/api/admin/payments")
async def payments(
    request: Request, person: Person, chosen: Annotated[PaymentFilters, Query()]
) -> JSONResponse:
    """Ava's own filter model, so the web takes exactly what Ava takes and checks it the same
    way (status and when need view=all); a filter left out isn't sent."""
    admin_only(person)
    state = web_state(request)
    params = {name: str(value) for name, value in chosen.model_dump(exclude_none=True).items()}
    response = await state.ava.call(
        "GET", "/v1/admin/payments", params=params, extra_headers=admin_headers(state)
    )
    return with_ava_cache_control(forwarded(response), dict(response.headers))


@router.get("/api/admin/payments/waiting-proofs")
async def waiting_proofs(request: Request, person: Person) -> JSONResponse:
    """The count beside Pembayaran in the menu, asked on every page: no list, no bank details."""
    admin_only(person)
    state = web_state(request)
    response = await state.ava.call(
        "GET", "/v1/admin/payments/waiting-proofs", extra_headers=admin_headers(state)
    )
    return forwarded(response)


@router.get("/api/admin/payments/income")
async def income(request: Request, person: Person) -> JSONResponse:
    """Each month's income (D143), passed on with Ava's no-store."""
    admin_only(person)
    state = web_state(request)
    response = await state.ava.call(
        "GET", "/v1/admin/payments/income", extra_headers=admin_headers(state)
    )
    return with_ava_cache_control(forwarded(response), dict(response.headers))


@router.get("/api/admin/payments/income.csv", response_model=None)
async def income_file(request: Request, person: Person) -> Response:
    """The file holds names, so it keeps Ava's no-store and downloads, never opens."""
    admin_only(person)
    state = web_state(request)
    path = "/v1/admin/payments/income.csv"
    return passed_file(await state.ava.call("GET", path, extra_headers=admin_headers(state)))


@router.get("/api/admin/payments/{request_id}/proofs/{proof_id}", response_model=None)
async def proof(
    request: Request, person: Person, request_id: uuid.UUID, proof_id: uuid.UUID
) -> Response:
    """Passed on with Ava's safe headers, as a receipt is: a photo opens in the page, a PDF
    only downloads, and neither can run a script."""
    admin_only(person)
    state = web_state(request)
    path = _admin_path(request_id, f"proofs/{proof_id}")
    return passed_file(await state.ava.call("GET", path, extra_headers=admin_headers(state)))


@router.post("/api/admin/payments/{request_id}/reject")
async def reject(
    request: Request, person: Change, request_id: uuid.UUID, choice: RejectChoice
) -> JSONResponse:
    admin_only(person)
    body: dict[str, object] = {"reason": choice.reason}
    return await _decided(web_state(request), request_id, "reject", body)


@router.post("/api/admin/payments/{request_id}/{action}")
async def decide(
    request: Request, person: Change, request_id: uuid.UUID, action: PlainAction
) -> JSONResponse:
    admin_only(person)
    return await _decided(web_state(request), request_id, action, None)
