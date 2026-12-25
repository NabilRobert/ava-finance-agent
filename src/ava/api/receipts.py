"""Ava's receipt routes (D32): attach a file to an entry, open one receipt, or delete it.

POST   /v1/attachments                   attach a file to one of the caller's entries
GET    /v1/attachments/{attachment_id}   the file, for its owner only
DELETE /v1/attachments/{attachment_id}   delete it

The work of attaching is in attach.py. A file is sent so a browser can't run
anything in it: images open in the page, PDFs only download (a PDF can carry scripts),
`nosniff` stops a browser guessing another type, and a sandbox policy covers the rest.
Nothing is cached, since the file is private.
"""

import asyncio
import uuid
from typing import Annotated, Self

from fastapi import APIRouter, File, Form, HTTPException, Query, Request, Response, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator, model_validator

from ava.api.ledger_models import AttachedResponse, DeletedResponse
from ava.api.shared import (
    CallerKey,
    IdempotencyKey,
    refusal_of,
    result_response,
    state_of,
)
from ava.entries.attach import AttachRequest, attach
from ava.entries.files import MAX_FILE_BYTES
from ava.entries.receipts import DamagedFileError, delete_receipt, open_receipt
from ava.metadata.vocabulary import DocumentType
from ava.parsing.amount import MAX_ENTRY_RUPIAH, MAX_ENTRY_YEN, Currency
from ava.parsing.sensitive import looks_sensitive
from ava.request.fields import BoundedDay, EntryName
from ava.request.gates import Admission, Transaction
from ava.request.owners import owner_of

router = APIRouter()
NOT_THEIRS = "no such receipt of this owner's"
DAMAGED = "the receipt's file is damaged and can't be opened: delete it and attach it again"
SAFE_FILE_HEADERS = {
    "Cache-Control": "private, no-store",
    "X-Content-Type-Options": "nosniff",
    "Content-Security-Policy": "default-src 'none'; sandbox",
}


class Whose(BaseModel):
    """Who asks, and for whom: the person, and the business when they act for one."""

    user_id: uuid.UUID
    business_id: uuid.UUID | None = None


class OpenQuery(Whose):
    download: bool = False  # an image opens in the page unless the person asked to download


@router.get("/v1/attachments/{attachment_id}", response_model=None)
async def open_file(
    request: Request,
    attachment_id: uuid.UUID,
    query: Annotated[OpenQuery, Query()],
    caller_key: CallerKey = None,
) -> Response:
    state = state_of(request)
    admission = Admission(caller_key, None, query.user_id, query.business_id)
    async with state.engine.begin() as connection:
        refusal = await refusal_of(connection, admission, "read")
        if refusal is not None:
            return refusal
        try:
            opened = await open_receipt(
                connection, owner_of(admission), attachment_id, state.keys.master_key, state.files
            )
        except FileNotFoundError:
            raise HTTPException(status_code=404, detail="the receipt's file is missing") from None
        except DamagedFileError:
            raise HTTPException(status_code=410, detail=DAMAGED) from None
    if opened is None:
        raise HTTPException(status_code=404, detail=NOT_THEIRS)
    is_image = opened.media_type.startswith("image/")
    disposition = "inline" if is_image and not query.download else "attachment"
    headers = {
        **SAFE_FILE_HEADERS,
        "Content-Disposition": f'{disposition}; filename="{opened.file_name}"',
    }
    return Response(opened.content, media_type=opened.media_type, headers=headers)


@router.delete("/v1/attachments/{attachment_id}", response_model=DeletedResponse)
async def delete_file(
    request: Request,
    attachment_id: uuid.UUID,
    whose: Annotated[Whose, Query()],
    caller_key: CallerKey = None,
) -> DeletedResponse | JSONResponse:
    state = state_of(request)
    admission = Admission(caller_key, None, whose.user_id, whose.business_id)
    async with state.engine.begin() as connection:
        refusal = await refusal_of(connection, admission, "correct")
        if refusal is not None:
            return refusal
        if not await delete_receipt(connection, owner_of(admission), attachment_id):
            raise HTTPException(status_code=404, detail=NOT_THEIRS)
    await asyncio.to_thread(state.files.delete_after_commit, attachment_id)
    return DeletedResponse()


class AttachForm(BaseModel):
    """A missing field is G2's recorded refusal; a field out of bounds is a 422 here."""

    user_id: uuid.UUID
    business_id: uuid.UUID | None = None
    document_type: DocumentType
    entry_id: uuid.UUID | None = None
    transaction_name: EntryName | None = None
    amount_minor: int | None = Field(default=None, gt=0, le=MAX_ENTRY_RUPIAH)
    currency: str | None = None
    occurred_on: BoundedDay

    @field_validator("transaction_name")
    @classmethod
    def name_has_no_card_number(cls, name: str | None) -> str | None:
        # A new entry is kept from this name (attach.py: _keep_entry), so it passes the check
        # a message does (bug 124). Callers send a saved entry's name, which already passed.
        if name is not None and looks_sensitive(name):
            raise ValueError("sensitive_number: the name looks like a card or account number")
        return name

    @model_validator(mode="after")
    def yen_fits_its_limit(self) -> Self:
        if self.currency == Currency.JPY and (self.amount_minor or 0) > MAX_ENTRY_YEN:
            raise ValueError(f"a yen entry is at most ¥{MAX_ENTRY_YEN:,}")
        return self


# Answered as JSONResponse, so the status can follow a refusal's reason (result_response);
# the model documents the answer when the file is kept.
@router.post("/v1/attachments", response_model=AttachedResponse)
async def attach_file(
    request: Request,
    form: Annotated[AttachForm, Form()],
    file: Annotated[UploadFile, File()],
    caller_key: CallerKey = None,
    idempotency_key: IdempotencyKey = None,
) -> JSONResponse:
    state = state_of(request)
    # Read one byte past the limit, so an oversized upload is refused without reading it all.
    content = await file.read(MAX_FILE_BYTES + 1)
    transaction = Transaction(
        form.entry_id, form.transaction_name, form.amount_minor, form.currency
    )
    admission = Admission(caller_key, idempotency_key, form.user_id, form.business_id, transaction)
    attach_request = AttachRequest(
        admission, form.document_type, form.occurred_on, content, state.services.limits
    )
    return result_response(await attach(state.engine, attach_request, state.keys, state.files))
