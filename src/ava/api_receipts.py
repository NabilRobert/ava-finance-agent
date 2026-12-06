"""Ava's receipt routes (D32): open one receipt, or delete it.

GET    /v1/attachments/{attachment_id}   the file, for its owner only
DELETE /v1/attachments/{attachment_id}   delete it

Attaching is POST /v1/attachments, in api.py. A file is sent so a browser can't run
anything in it: images open in the page, PDFs only download (a PDF can carry scripts),
`nosniff` stops a browser guessing another type, and a sandbox policy covers the rest.
Nothing is cached, since the file is private.
"""

import asyncio
import uuid
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from ava.api_shared import CallerKey, refusal_of, require_caller, state_of
from ava.gates import Admission
from ava.owners import owner_of
from ava.receipts import delete_receipt, open_receipt

router = APIRouter()
NOT_THEIRS = "no such receipt of this owner's"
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
    require_caller(state, caller_key)
    admission = Admission(caller_key, None, query.user_id, query.business_id)
    async with state.engine.begin() as connection:
        refusal = await refusal_of(connection, admission)
        if refusal is not None:
            return refusal
        try:
            opened = await open_receipt(
                connection, owner_of(admission), attachment_id, state.keys.master_key, state.files
            )
        except FileNotFoundError:
            raise HTTPException(status_code=404, detail="the receipt's file is missing") from None
    if opened is None:
        raise HTTPException(status_code=404, detail=NOT_THEIRS)
    is_image = opened.media_type.startswith("image/")
    disposition = "inline" if is_image and not query.download else "attachment"
    headers = {
        **SAFE_FILE_HEADERS,
        "Content-Disposition": f'{disposition}; filename="{opened.file_name}"',
    }
    return Response(opened.content, media_type=opened.media_type, headers=headers)


@router.delete("/v1/attachments/{attachment_id}", response_model=None)
async def delete_file(
    request: Request,
    attachment_id: uuid.UUID,
    whose: Annotated[Whose, Query()],
    caller_key: CallerKey = None,
) -> dict[str, str] | JSONResponse:
    state = state_of(request)
    require_caller(state, caller_key)
    admission = Admission(caller_key, None, whose.user_id, whose.business_id)
    async with state.engine.begin() as connection:
        refusal = await refusal_of(connection, admission)
        if refusal is not None:
            return refusal
        if not await delete_receipt(connection, owner_of(admission), attachment_id):
            raise HTTPException(status_code=404, detail=NOT_THEIRS)
    await asyncio.to_thread(state.files.delete, attachment_id)  # after the commit, as in deletion
    return {"status": "deleted"}
