"""The web's entry routes: each one is Ava's route for the signed-in person (D19, D22).

The browser never names a user: the user id comes from the session. It may
name a business (`business_id`), and Ava's gates check that the person is an
approved member of it (G4).

GET    /api/entries                       list, with filters and totals
GET    /api/entries/monthly               sums per month, for the chart
POST   /api/entries/drafts                a message → a draft
POST   /api/entries/drafts/form           the form → a draft
POST   /api/entries/drafts/{id}/confirm   save it (✅)
DELETE /api/entries/drafts/{id}           drop it
PATCH  /api/entries/{id}                  change a saved entry (D32)
DELETE /api/entries/{id}                  delete it and its receipts
POST   /api/questions                     ask; the answer streams as JSON lines

Receipts (attaching, opening, deleting) are in routes_receipts.py, and the Ask thread in
routes_chat.py. A message and a question sent from Ask join that thread: they reach Ava
with `channel` set to "web" (D37).
"""

import json
import logging
import uuid
from collections.abc import AsyncGenerator
from datetime import date
from typing import Annotated, Any

import httpx
from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

from ava_client import owned_body
from web.sessions import Change, Person
from web.state import YOSAN_FAILED, forwarded, web_state

router = APIRouter()
log = logging.getLogger(__name__)
WEB_CHANNEL = "web"  # where Ava's Ask thread says a message came from (D37)
BusinessId = Annotated[uuid.UUID | None, Query()]


class EntryFilter(BaseModel):
    business_id: uuid.UUID | None = None
    date_from: date | None = None
    date_to: date | None = None
    direction: str | None = None


class MessageBody(BaseModel):
    text: str = Field(min_length=1, max_length=4096)
    business_id: uuid.UUID | None = None


class FormBody(BaseModel):
    transaction_name: str = Field(min_length=1, max_length=200)
    amount_minor: int
    direction: str = "spending"
    occurred_on: date
    business_id: uuid.UUID | None = None
    currency: str | None = None  # IDR or JPY; Ava checks it (D39)


class ConfirmBody(BaseModel):
    amount_minor: int | None = None
    category: str | None = Field(default=None, min_length=1, max_length=40)  # D31
    business_id: uuid.UUID | None = None


class EntryChangeBody(BaseModel):
    transaction_name: str | None = Field(default=None, min_length=1, max_length=200)
    amount_minor: int | None = None
    occurred_on: date | None = None
    direction: str | None = None
    category: str | None = Field(default=None, min_length=1, max_length=40)
    remember_category: bool = False  # "Ingat untuk …" (D31)
    business_id: uuid.UUID | None = None


class QuestionBody(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    business_id: uuid.UUID | None = None


def business_text(business_id: uuid.UUID | None) -> str | None:
    return None if business_id is None else str(business_id)


def _body(person_id: str, body: BaseModel) -> dict[str, Any]:
    """A browser body as Ava's: the session's user, and the business if one was named."""
    fields = body.model_dump(mode="json", exclude={"business_id"}, exclude_none=True)
    return owned_body(person_id, business_text(getattr(body, "business_id", None)), **fields)


@router.get("/api/entries")
async def list_entries(
    request: Request, person: Person, entry_filter: Annotated[EntryFilter, Query()]
) -> JSONResponse:
    params = _body(person.user_id, entry_filter)
    return forwarded(await web_state(request).ava.call("GET", "/v1/entries", params=params))


@router.get("/api/entries/monthly")
async def entries_by_month(
    request: Request,
    person: Person,
    business_id: BusinessId = None,
    months: Annotated[int, Query(ge=1, le=24)] = 12,
) -> JSONResponse:
    params = owned_body(person.user_id, business_text(business_id), months=months)
    return forwarded(await web_state(request).ava.call("GET", "/v1/entries/monthly", params=params))


@router.post("/api/entries/drafts")
async def draft_from_message(request: Request, person: Change, body: MessageBody) -> JSONResponse:
    ava_body = {**_body(person.user_id, body), "channel": WEB_CHANNEL}
    return forwarded(await web_state(request).ava.call("POST", "/v1/entries/drafts", body=ava_body))


@router.post("/api/entries/drafts/form")
async def draft_from_form(request: Request, person: Change, body: FormBody) -> JSONResponse:
    ava_body = _body(person.user_id, body)
    path = "/v1/entries/drafts/form"
    return forwarded(await web_state(request).ava.call("POST", path, body=ava_body))


@router.post("/api/entries/drafts/{draft_id}/confirm")
async def confirm(
    request: Request, person: Change, draft_id: uuid.UUID, body: ConfirmBody
) -> JSONResponse:
    path = f"/v1/entries/drafts/{draft_id}/confirm"
    ava_body = _body(person.user_id, body)
    return forwarded(await web_state(request).ava.call("POST", path, body=ava_body))


@router.delete("/api/entries/drafts/{draft_id}")
async def discard(
    request: Request, person: Change, draft_id: uuid.UUID, business_id: BusinessId = None
) -> JSONResponse:
    params = owned_body(person.user_id, business_text(business_id))
    path = f"/v1/entries/drafts/{draft_id}"
    return forwarded(await web_state(request).ava.call("DELETE", path, params=params))


@router.patch("/api/entries/{entry_id}")
async def change_saved(
    request: Request, person: Change, entry_id: uuid.UUID, body: EntryChangeBody
) -> JSONResponse:
    ava_body = _body(person.user_id, body)
    path = f"/v1/entries/{entry_id}"
    return forwarded(await web_state(request).ava.call("PATCH", path, body=ava_body))


@router.delete("/api/entries/{entry_id}")
async def delete_saved(
    request: Request, person: Change, entry_id: uuid.UUID, business_id: BusinessId = None
) -> JSONResponse:
    params = owned_body(person.user_id, business_text(business_id))
    path = f"/v1/entries/{entry_id}"
    return forwarded(await web_state(request).ava.call("DELETE", path, params=params))


@router.post("/api/questions")
async def ask(request: Request, person: Change, body: QuestionBody) -> StreamingResponse:
    """Ava's events, one JSON object per line; a refusal is one line with its reason."""
    ava = web_state(request).ava

    async def json_lines() -> AsyncGenerator[str]:
        business_id = business_text(body.business_id)
        try:
            async for event in ava.ask(person.user_id, body.question, business_id, WEB_CHANNEL):
                yield json.dumps(event) + "\n"
        except (httpx.TransportError, ValueError) as error:
            # The stream has begun, so the app's 503 handler can't answer any more: say it
            # here. ValueError: Yosan answered with a crash page, not JSON lines.
            log.warning("a question's stream from Yosan broke: %s", type(error).__name__)
            yield json.dumps({"type": "error", "detail": YOSAN_FAILED}) + "\n"

    return StreamingResponse(json_lines(), media_type="application/x-ndjson")
