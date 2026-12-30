"""The proof of a transfer (D133): a photo or a PDF, kept sealed for the admin to look at.

The same checks and shrinking as a receipt, and nothing else in common with one: it isn't
an entry's, doesn't count as a receipt, isn't in the export and never reaches a model.
"""

import asyncio
import hashlib
import hmac
import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Final

from sqlalchemy import exists, func, select, update
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from ava.content.payment_tables import payment_proofs, payment_requests
from ava.crypto import derived_key, owner_data_key, seal
from ava.database.owner_scope import scope_to
from ava.entries.file_store import FileStore
from ava.entries.files import WEBP, CheckedFile, check_file, shrink_image
from ava.entries.receipt_room import QUOTA_WINDOW, check_disk
from ava.entries.receipts import open_damaged_or_not
from ava.metadata.records import Owner
from ava.metadata.vocabulary import OwnerKind, RefusalReason
from ava.payments.proof_alert import ring_admin
from ava.payments.requests import (
    MAX_PROOFS_PER_TRY,
    PROOF_BYTES_PER_DAY,
    PlanRequest,
    reread,
    unpaid_request,
)
from ava.payments.vocabulary import PlanRequestError, RequestProblem, RequestState
from ava.request.gates import Admission, RefusedError, check_people, not_pending

SENT_HASH_KEY: Final = b"ava payment proofs"


@dataclass(frozen=True)
class ProofKeeper:
    """What keeping or opening a proof needs from the server."""

    files: FileStore  # the proofs' own folder (proof_files.py: proof_store)
    master_key: bytes
    admin_telegram_id: int | None = None  # whose bell rings for a new try; None: nobody's


@dataclass(frozen=True)
class OpenedProof:
    content: bytes
    media_type: str


@dataclass(frozen=True)
class AddedProof:
    request: PlanRequest
    is_new_try: bool  # the first proof since the sign-up or a rejection: the admin hears of it


async def add_proof(
    engine: AsyncEngine, admission: Admission, sent: bytes, keeper: ProofKeeper, now: datetime
) -> AddedProof:
    """Keeps the file on the person's open request, which then waits for the admin. The
    same file again in one try changes nothing.

    The file is written just before its row commits; whatever stops the commit removes it."""
    proof_id = uuid.uuid4()
    is_committed = False
    try:
        async with engine.begin() as connection:
            # Paying stays open while frozen for not paying (D160), so no start date is needed.
            await check_people(connection, admission, "pay", starts_on=None)
            request = await unpaid_request(connection, admission.user_id, now)
            sent_hash = _hash_of(keeper.master_key, sent)
            if not await _is_kept_already(connection, request, sent_hash):
                await _keep(connection, request, (proof_id, sent, sent_hash), keeper, now)
            changed = await reread(connection, request)
            is_new_try = request.state != RequestState.PROOF_SENT
            if is_new_try and keeper.admin_telegram_id is not None:
                await ring_admin(connection, keeper.admin_telegram_id, changed)
        is_committed = True
        return AddedProof(changed, is_new_try)
    finally:
        if not is_committed:
            await asyncio.to_thread(keeper.files.delete_after_commit, proof_id)


def _hash_of(master_key: bytes, sent: bytes) -> str:
    return hmac.new(derived_key(master_key, SENT_HASH_KEY), sent, hashlib.sha256).hexdigest()


async def _is_kept_already(
    connection: AsyncConnection, request: PlanRequest, sent_hash: str
) -> bool:
    """The file is already on this try. After a rejection a new try begins, so sending the
    same file again counts as an answer to it."""
    if request.state != RequestState.PROOF_SENT:
        return False
    try_began = request.decided_at or request.created_at
    found = await connection.scalar(
        select(
            exists().where(
                payment_proofs.c.request_id == request.request_id,
                payment_proofs.c.sent_hash == sent_hash,
                payment_proofs.c.created_at >= try_began,
            )
        )
    )
    return bool(found)


async def _keep(
    connection: AsyncConnection,
    request: PlanRequest,
    proof: tuple[uuid.UUID, bytes, str],  # its id, the file as sent, and that file's hash
    keeper: ProofKeeper,
    now: datetime,
) -> None:
    if request.proofs_in_try >= MAX_PROOFS_PER_TRY:
        raise PlanRequestError(RequestProblem.TOO_MANY_FILES)
    proof_id, sent, sent_hash = proof
    check_disk(keeper.files)
    checked = await _checked_and_shrunk(sent)
    await _check_room(connection, request.user_id, len(checked.content), now)
    owner = Owner(kind=OwnerKind.USER, owner_id=request.user_id)
    data_key = await owner_data_key(connection, keeper.master_key, owner)
    sealed = seal(data_key, checked.content, proof_id.bytes)
    await connection.execute(
        payment_proofs.insert().values(
            proof_id=proof_id,
            request_id=request.request_id,
            media_type=checked.media_type,
            size_bytes=len(checked.content),
            sent_hash=sent_hash,
            created_at=now,
        )
    )
    await connection.execute(
        update(payment_requests)
        .where(payment_requests.c.request_id == request.request_id)
        .values(
            state=RequestState.PROOF_SENT,
            proof_sent_at=func.coalesce(payment_requests.c.proof_sent_at, now),
            reject_reason=None,
            whatsapp_notice_due_at=None,
        )
    )
    await asyncio.to_thread(keeper.files.write, proof_id, sealed)


async def _check_room(
    connection: AsyncConnection, user_id: uuid.UUID, incoming_bytes: int, now: datetime
) -> None:
    """Refuses a proof past the person's room for the last 24 hours, over all their requests,
    cancelled ones too. Two at once can't both pass: `unpaid_request` took their turn."""
    kept = await connection.scalar(
        select(func.coalesce(func.sum(payment_proofs.c.size_bytes), 0))
        .join(payment_requests, payment_requests.c.request_id == payment_proofs.c.request_id)
        .where(
            payment_requests.c.user_id == user_id,
            payment_proofs.c.created_at >= now - QUOTA_WINDOW,
        )
    )
    if (kept or 0) + incoming_bytes > PROOF_BYTES_PER_DAY:
        raise RefusedError(RefusalReason.RATE_LIMITED)


async def _checked_and_shrunk(sent: bytes) -> CheckedFile:
    checked = check_file(sent)
    if not checked.media_type.startswith("image/"):
        return checked
    # In a thread: decoding a 10 MB photo would hold up every other request.
    return CheckedFile(WEBP, await asyncio.to_thread(shrink_image, checked.content))


@dataclass(frozen=True)
class ProofShown:
    """A proof as the lists name it."""

    proof_id: uuid.UUID
    media_type: str
    sent_at: datetime


async def proofs_of(
    connection: AsyncConnection, request_ids: list[uuid.UUID]
) -> dict[uuid.UUID, list[ProofShown]]:
    """Each request's proofs, oldest first; a request with none isn't a key."""
    rows = await connection.execute(
        select(
            payment_proofs.c.request_id,
            payment_proofs.c.proof_id,
            payment_proofs.c.media_type,
            payment_proofs.c.created_at,
        )
        .where(payment_proofs.c.request_id.in_(request_ids))
        .order_by(payment_proofs.c.created_at, payment_proofs.c.proof_id)
    )
    found: dict[uuid.UUID, list[ProofShown]] = {}
    for row in rows:
        found.setdefault(row.request_id, []).append(
            ProofShown(row.proof_id, row.media_type, row.created_at)
        )
    return found


async def open_proof(
    connection: AsyncConnection,
    request_id: uuid.UUID,
    proof_id: uuid.UUID,
    keeper: ProofKeeper,
    user_id: uuid.UUID | None,
) -> OpenedProof | None:
    """The proof, opened with its person's data key; None when the request has no such one,
    or it isn't `user_id`'s. The admin passes None: they may open anyone's.

    Raises FileNotFoundError when its file is gone, DamagedFileError when it can't open."""
    found = (
        await connection.execute(
            select(payment_proofs.c.media_type, payment_requests.c.user_id)
            .join(payment_requests, payment_requests.c.request_id == payment_proofs.c.request_id)
            .where(
                payment_proofs.c.proof_id == proof_id,
                payment_proofs.c.request_id == request_id,
                not_pending(OwnerKind.USER, payment_requests.c.user_id),
                *([] if user_id is None else [payment_requests.c.user_id == user_id]),
            )
        )
    ).first()
    if found is None:
        return None
    owner = Owner(kind=OwnerKind.USER, owner_id=found.user_id)
    await scope_to(connection, owner)  # the data key's row security shows only its owner's
    data_key = await owner_data_key(connection, keeper.master_key, owner)
    sealed = await asyncio.to_thread(keeper.files.read, proof_id)
    return OpenedProof(open_damaged_or_not(data_key, sealed, proof_id), found.media_type)
