"""The web's receipt routes: Ava's, for the signed-in person (D19, D32).

POST   /api/attachments        attach a file to an entry
GET    /api/attachments/{id}   open it (images in the page, ?download=true to save)
DELETE /api/attachments/{id}   delete it
GET    /api/export             everything the person (or a business) keeps, as one ZIP (D38)

The page shows a receipt with a plain <img src>, so opening one is a GET that the
session cookie authorises; Ava checks that the file is this person's (or their
business's) before opening it.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, Query, Request, Response, UploadFile
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, ValidationError
from starlette.background import BackgroundTask

from ava.entries.files import MAX_FILE_BYTES
from ava.request.fields import BoundedDay
from ava_client import Upload, owned_body
from web.routes.entries import BusinessId, business_text
from web.sessions import Change, Person
from web.state import forwarded, web_state

router = APIRouter()
OK = 200
# What the browser needs from Ava's answer to show the file safely (src/ava/api/receipts.py).
PASSED_HEADERS = (
    "content-disposition",
    "cache-control",
    "x-content-type-options",
    "content-security-policy",
)


class AttachedEntry(BaseModel):
    """The entry a file belongs to, as the list showed it."""

    entry_id: uuid.UUID
    transaction_name: str
    amount_minor: int
    currency: str
    occurred_on: BoundedDay
    business_id: uuid.UUID | None = None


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
    business_id = business_text(attached.business_id)
    response = await web_state(request).ava.attach(person.user_id, fields, upload, business_id)
    return forwarded(response)


@router.get("/api/attachments/{attachment_id}", response_model=None)
async def open_receipt(
    request: Request,
    person: Person,
    attachment_id: uuid.UUID,
    business_id: BusinessId = None,
    download: Annotated[bool, Query()] = False,
) -> Response:
    params = owned_body(person.user_id, business_text(business_id), download=download)
    path = f"/v1/attachments/{attachment_id}"
    answer = await web_state(request).ava.call("GET", path, params=params)
    if answer.status_code != OK:
        return forwarded(answer)
    headers = {name: answer.headers[name] for name in PASSED_HEADERS if name in answer.headers}
    media_type = answer.headers.get("content-type", "application/octet-stream")
    return Response(answer.content, media_type=media_type, headers=headers)


@router.delete("/api/attachments/{attachment_id}")
async def delete_receipt(
    request: Request, person: Change, attachment_id: uuid.UUID, business_id: BusinessId = None
) -> JSONResponse:
    params = owned_body(person.user_id, business_text(business_id))
    path = f"/v1/attachments/{attachment_id}"
    return forwarded(await web_state(request).ava.call("DELETE", path, params=params))


@router.get("/api/export", response_model=None)
async def export_my_data(
    request: Request, person: Person, business_id: BusinessId = None
) -> Response:
    """Every entry as CSV and every receipt, as Ava builds it (src/ava/exports.py), passed
    on as it arrives: a large export never sits whole in the web back end's memory."""
    params = owned_body(person.user_id, business_text(business_id))
    answer = await web_state(request).ava.open_stream("/v1/exports", params=params)
    if answer.status_code != OK:
        await answer.aread()
        await answer.aclose()
        return forwarded(answer)
    headers = {name: answer.headers[name] for name in PASSED_HEADERS if name in answer.headers}
    return StreamingResponse(
        answer.aiter_bytes(),
        media_type="application/zip",
        headers=headers,
        background=BackgroundTask(answer.aclose),
    )
