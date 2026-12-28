"""One proof of a payment, opened: the admin's route and the person's own give the same
answer. An image opens in the page and a PDF only downloads, as a receipt does."""

import uuid

from fastapi import HTTPException, Response
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.api.receipts import SAFE_FILE_HEADERS
from ava.entries.receipts import EXTENSIONS, DamagedFileError
from ava.payments.proofs import ProofKeeper, open_proof

NOT_FOUND = 404
GONE = 410
NO_SUCH_PROOF = "no such proof on this request"
MISSING = "the proof's file is missing: it has to be sent again"
DAMAGED = "the proof's file is damaged: it has to be sent again"


async def proof_answer(
    connection: AsyncConnection,
    proof: tuple[uuid.UUID, uuid.UUID],  # its request's id, and its own
    keeper: ProofKeeper,
    user_id: uuid.UUID | None,
) -> Response:
    """`user_id`: whose it must be; None for the admin, who may open anyone's."""
    request_id, proof_id = proof
    try:
        opened = await open_proof(connection, request_id, proof_id, keeper, user_id)
    except FileNotFoundError:
        raise HTTPException(status_code=NOT_FOUND, detail=MISSING) from None
    except DamagedFileError:
        raise HTTPException(status_code=GONE, detail=DAMAGED) from None
    if opened is None:
        raise HTTPException(status_code=NOT_FOUND, detail=NO_SUCH_PROOF)
    disposition = "inline" if opened.media_type.startswith("image/") else "attachment"
    name = f"bukti-{proof_id}.{EXTENSIONS.get(opened.media_type, 'bin')}"
    headers = {**SAFE_FILE_HEADERS, "Content-Disposition": f'{disposition}; filename="{name}"'}
    return Response(opened.content, media_type=opened.media_type, headers=headers)
