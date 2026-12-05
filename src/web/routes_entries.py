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
POST   /api/questions                     ask; the answer streams as JSON lines
POST   /api/attachments                   attach a file to an entry
"""

import json
import uuid
from collections.abc import AsyncGenerator
from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field, ValidationError

from ava.files import MAX_FILE_BYTES
from ava_client import Upload, owned_body
from web.sessions import Change, Person
from web.state import forwarded, web_state

router = APIRouter()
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


class ConfirmBody(BaseModel):
    amount_minor: int | None = None
    category: str | None = Field(default=None, min_length=1, max_length=40)  # D31
    business_id: uuid.UUID | None = None


class AttachedEntry(BaseModel):
    """The entry a file belongs to, as the list showed it."""

    entry_id: uuid.UUID
    transaction_name: str
    amount_minor: int
    currency: str
    occurred_on: date
    business_id: uuid.UUID | None = None


class QuestionBody(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    business_id: uuid.UUID | None = None


def _business(business_id: uuid.UUID | None) -> str | None:
    return None if business_id is None else str(business_id)


def _body(person_id: str, body: BaseModel) -> dict[str, Any]:
    """A browser body as Ava's: the session's user, and the business if one was named."""
    fields = body.model_dump(mode="json", exclude={"business_id"}, exclude_none=True)
    return owned_body(person_id, _business(getattr(body, "business_id", None)), **fields)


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
    params = owned_body(person.user_id, _business(business_id), months=months)
    return forwarded(await web_state(request).ava.call("GET", "/v1/entries/monthly", params=params))


@router.post("/api/entries/drafts")
async def draft_from_message(request: Request, person: Change, body: MessageBody) -> JSONResponse:
    ava_body = _body(person.user_id, body)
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
    params = owned_body(person.user_id, _business(business_id))
    path = f"/v1/entries/drafts/{draft_id}"
    return forwarded(await web_state(request).ava.call("DELETE", path, params=params))


@router.post("/api/questions")
async def ask(request: Request, person: Change, body: QuestionBody) -> StreamingResponse:
    """Ava's events, one JSON object per line; a refusal is one line with its reason."""
    ava = web_state(request).ava

    async def json_lines() -> AsyncGenerator[str]:
        async for event in ava.ask(person.user_id, body.question, _business(body.business_id)):
            yield json.dumps(event) + "\n"

    return StreamingResponse(json_lines(), media_type="application/x-ndjson")


@router.post("/api/attachments")
async def attach(
    request: Request,
    person: Change,
    entry: Annotated[str, Form(description="the entry as JSON, from the list")],
    file: Annotated[UploadFile, File()],
) -> JSONResponse:
    try:
        attached = AttachedEntry.model_validate_json(entry)
    except ValidationError as error:
        raise HTTPException(status_code=422, detail=f"entry: {error.errors()[0]['msg']}") from None
    # One byte past the limit is enough for Ava to refuse it; the rest is never read.
    content = await file.read(MAX_FILE_BYTES + 1)
    content_type = file.content_type or "application/octet-stream"
    upload = Upload(content, file.filename or "file", content_type)
    fields = attached.model_dump(mode="json", exclude={"business_id"})
    business_id = _business(attached.business_id)
    response = await web_state(request).ava.attach(person.user_id, fields, upload, business_id)
    return forwarded(response)
