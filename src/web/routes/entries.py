"""The web's entry routes: each one is Ava's route for the signed-in person (D19, D22).

The browser never names a user: the user id comes from the session. It may
name a business (`business_id`), and Ava's gates check that the person is an
approved member of it (G4).

GET    /api/entries                       list, with filters and totals
GET    /api/entries/monthly               sums per month, for the chart
GET    /api/entries/totals                sums per day, month or year and per category, for Wawasan
GET    /api/entries/highlights            counts, biggest entries, sums per weekday, for Wawasan
POST   /api/entries/drafts                a message → a draft
POST   /api/entries/drafts/form           the form → a draft
POST   /api/entries/drafts/{id}/confirm   save it (✅)
PATCH  /api/entries/drafts/{id}           change it before saving; it comes back to confirm
DELETE /api/entries/drafts/{id}           drop it
PATCH  /api/entries/{id}                  change a saved entry (D32)
DELETE /api/entries/{id}                  delete it and its receipts
POST   /api/questions                     ask; the answer streams as JSON lines
POST   /api/questions/{id}/feedback       a thumbs up or down on an answer (A7)

Receipts (attaching, opening, deleting) are in routes/receipts.py, and the Ask thread in
routes/chat.py. A message and a question sent from Ask join that thread: they reach Ava
with `channel` set to "web" (D37).
"""

import json
import logging
import uuid
from collections.abc import AsyncGenerator
from datetime import date
from typing import Annotated

import httpx
from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

from ava.metadata.vocabulary import Rating
from ava.request.request_fields import (
    ConfirmFields,
    DraftChangeFields,
    EntryChangeFields,
    EntryFilterFields,
    EntryFormFields,
    MessageFields,
    QuestionFields,
)
from ava_client import FieldValue, owned_body
from web.sessions import Change, Person
from web.state import YOSAN_FAILED, forwarded, web_state

router = APIRouter()
log = logging.getLogger(__name__)
WEB_CHANNEL = "web"  # where Ava's Ask thread says a message came from (D37)
BusinessId = Annotated[uuid.UUID | None, Query()]


def business_text(business_id: uuid.UUID | None) -> str | None:
    return None if business_id is None else str(business_id)


def _body(person_id: str, body: BaseModel) -> dict[str, FieldValue]:
    """A browser body as Ava's: the session's user, and the business if one was named. The
    browser's fields are flat (request_fields.py): text, numbers, dates and flags."""
    fields = body.model_dump(mode="json", exclude={"business_id"}, exclude_none=True)
    return owned_body(person_id, business_text(getattr(body, "business_id", None)), **fields)


@router.get("/api/entries")
async def list_entries(
    request: Request, person: Person, entry_filter: Annotated[EntryFilterFields, Query()]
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


class RangeFields(BaseModel):
    """Wawasan's range; Yosan checks that it runs forwards."""

    date_from: date
    date_to: date
    business_id: uuid.UUID | None = None


class TotalsFilter(RangeFields):
    """The range and a grain; Yosan checks the grain and how long a range may be."""

    grain: str = Field(default="month", max_length=5)


@router.get("/api/entries/totals")
async def totals_for_range(
    request: Request, person: Person, totals_filter: Annotated[TotalsFilter, Query()]
) -> JSONResponse:
    params = owned_body(
        person.user_id,
        business_text(totals_filter.business_id),
        date_from=totals_filter.date_from.isoformat(),
        date_to=totals_filter.date_to.isoformat(),
        grain=totals_filter.grain,
    )
    return forwarded(await web_state(request).ava.call("GET", "/v1/entries/totals", params=params))


@router.get("/api/entries/highlights")
async def highlights_for_range(
    request: Request, person: Person, range_fields: Annotated[RangeFields, Query()]
) -> JSONResponse:
    params = _body(person.user_id, range_fields)
    path = "/v1/entries/highlights"
    return forwarded(await web_state(request).ava.call("GET", path, params=params))


@router.post("/api/entries/drafts")
async def draft_from_message(request: Request, person: Change, body: MessageFields) -> JSONResponse:
    ava_body = {**_body(person.user_id, body), "channel": WEB_CHANNEL}
    return forwarded(await web_state(request).ava.call("POST", "/v1/entries/drafts", body=ava_body))


@router.post("/api/entries/drafts/form")
async def draft_from_form(request: Request, person: Change, body: EntryFormFields) -> JSONResponse:
    ava_body = _body(person.user_id, body)
    path = "/v1/entries/drafts/form"
    return forwarded(await web_state(request).ava.call("POST", path, body=ava_body))


@router.post("/api/entries/drafts/{draft_id}/confirm")
async def confirm(
    request: Request, person: Change, draft_id: uuid.UUID, body: ConfirmFields
) -> JSONResponse:
    path = f"/v1/entries/drafts/{draft_id}/confirm"
    ava_body = _body(person.user_id, body)
    return forwarded(await web_state(request).ava.call("POST", path, body=ava_body))


@router.patch("/api/entries/drafts/{draft_id}")
async def change_draft(
    request: Request, person: Change, draft_id: uuid.UUID, body: DraftChangeFields
) -> JSONResponse:
    path = f"/v1/entries/drafts/{draft_id}"
    ava_body = _body(person.user_id, body)
    return forwarded(await web_state(request).ava.call("PATCH", path, body=ava_body))


@router.delete("/api/entries/drafts/{draft_id}")
async def discard(
    request: Request, person: Change, draft_id: uuid.UUID, business_id: BusinessId = None
) -> JSONResponse:
    params = owned_body(person.user_id, business_text(business_id))
    path = f"/v1/entries/drafts/{draft_id}"
    return forwarded(await web_state(request).ava.call("DELETE", path, params=params))


@router.patch("/api/entries/{entry_id}")
async def change_saved(
    request: Request, person: Change, entry_id: uuid.UUID, body: EntryChangeFields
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
async def ask(request: Request, person: Change, body: QuestionFields) -> StreamingResponse:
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


class FeedbackFields(BaseModel):
    rating: Rating
    business_id: uuid.UUID | None = None


@router.post("/api/questions/{request_id}/feedback")
async def rate_answer(
    request: Request, person: Change, request_id: uuid.UUID, body: FeedbackFields
) -> JSONResponse:
    """The thumb for the person's own answer; Yosan checks it is theirs."""
    ava_body = owned_body(person.user_id, business_text(body.business_id), rating=body.rating)
    path = f"/v1/questions/{request_id}/feedback"
    return forwarded(await web_state(request).ava.call("POST", path, body=ava_body))
