"""Ava's export route (D38, rule 7): everything an owner keeps, as one ZIP.

GET /v1/exports   every entry as CSV and every receipt as a file, for the owner only

Behind the caller key, with the gates any read runs (G3, G4): a person exports their own
data, or a business they're an approved member of. At most 3 exports per person per 10
minutes (`rate_limits.py`): each opens every receipt.
"""

from collections.abc import Iterator
from datetime import UTC, datetime
from typing import IO, Annotated

from fastapi import APIRouter, Query, Request, Response
from fastapi.responses import StreamingResponse

from ava.api.receipts import SAFE_FILE_HEADERS, Whose
from ava.api.shared import CallerKey, plans_start_of, refusal_of, refused_read, state_of
from ava.exports import build_export
from ava.request.gates import Admission, RefusedError
from ava.request.owners import owner_of

router = APIRouter()
CHUNK_BYTES = 64 * 1024


def _chunks(spool: IO[bytes]) -> Iterator[bytes]:
    try:
        while chunk := spool.read(CHUNK_BYTES):
            yield chunk
    finally:
        spool.close()


@router.get("/v1/exports", response_model=None)
async def export(
    request: Request, whose: Annotated[Whose, Query()], caller_key: CallerKey = None
) -> Response:
    state = state_of(request)
    admission = Admission(caller_key, None, whose.user_id, whose.business_id)
    async with state.engine.begin() as connection:
        refusal = await refusal_of(connection, admission, "read", starts_on=plans_start_of(request))
        if refusal is not None:
            return refusal
        try:
            await state.services.limits.admit_export(admission.user_id)
        except RefusedError as limited:
            return refused_read(limited)
        spool = await build_export(
            connection, owner_of(admission), state.keys.master_key, state.files
        )
    name = f"yosan-catatan-{datetime.now(UTC).date().isoformat()}.zip"
    headers = {**SAFE_FILE_HEADERS, "Content-Disposition": f'attachment; filename="{name}"'}
    return StreamingResponse(_chunks(spool), media_type="application/zip", headers=headers)
