"""Attaching a file to an entry (A1-A3): gate, check, shrink, encrypt, store.

The sealed file goes to the server's disk (src/ava/file_store.py, D18) and its
row to Postgres; a file whose row doesn't commit is removed again.

No model is involved (D10), so this takes milliseconds and runs in the request.
Every attempt is recorded as metadata, refusals included.
"""

import asyncio
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from ava.content.tables import attachments, idempotency_keys, ledger_entries
from ava.crypto import Sealed, owner_data_key, seal
from ava.file_store import FileStore
from ava.files import MAX_FILES_PER_ENTRY, WEBP, FileRefusedError, check_file, shrink_image
from ava.gates import Admission, RefusedError, admit, remember_result
from ava.metadata.records import Owner
from ava.metadata.vocabulary import (
    DocumentType,
    RefusalReason,
    RequestKind,
    RequestStatus,
    StepKind,
)
from ava.owners import owner_of
from ava.recording import Recorder


@dataclass(frozen=True)
class AttachRequest:
    admission: Admission
    document_type: DocumentType
    occurred_on: date
    file: bytes


@dataclass(frozen=True)
class AttachKeys:
    caller_key: str
    master_key: bytes


async def _keep_entry(connection: AsyncConnection, request: AttachRequest) -> uuid.UUID:
    """Keeps a copy of the entry the file belongs to (stand-in for Project 9's ledger)."""
    transaction = request.admission.transaction
    assert transaction is not None and transaction.entry_id is not None  # checked by G2
    await connection.execute(
        insert(ledger_entries)
        .values(
            entry_id=transaction.entry_id,
            user_id=None if request.admission.business_id else request.admission.user_id,
            business_id=request.admission.business_id,
            transaction_name=transaction.transaction_name,
            amount_minor=transaction.amount_minor,
            currency=transaction.currency,
            occurred_on=request.occurred_on,
        )
        .on_conflict_do_nothing()
    )
    return transaction.entry_id


async def _check_room(connection: AsyncConnection, request: AttachRequest) -> None:
    """Refuses a sixth receipt on one entry. The entry's row is locked first, so two files
    arriving at once are counted one after the other."""
    entry_id = await _keep_entry(connection, request)
    await connection.execute(
        select(ledger_entries.c.entry_id)
        .where(ledger_entries.c.entry_id == entry_id)
        .with_for_update()
    )
    kept = await connection.scalar(
        select(func.count()).select_from(attachments).where(attachments.c.entry_id == entry_id)
    )
    if (kept or 0) >= MAX_FILES_PER_ENTRY:
        raise FileRefusedError(RefusalReason.TOO_MANY_FILES)


@dataclass(frozen=True)
class _SealedFile:
    attachment_id: uuid.UUID
    owner: Owner
    media_type: str
    size_bytes: int
    sealed: Sealed


async def _seal_file(
    connection: AsyncConnection, recorder: Recorder, request: AttachRequest, keys: AttachKeys
) -> _SealedFile:
    with recorder.step(StepKind.CHECK_FILE):
        checked = check_file(request.file)
    content, media_type = checked.content, checked.media_type
    if media_type.startswith("image/"):
        with recorder.step(StepKind.SHRINK):
            content, media_type = shrink_image(content), WEBP
    attachment_id, owner = uuid.uuid4(), owner_of(request.admission)
    with recorder.step(StepKind.ENCRYPT):
        data_key = await owner_data_key(connection, keys.master_key, owner)
        sealed = seal(data_key, content, attachment_id.bytes)
    return _SealedFile(attachment_id, owner, media_type, len(content), sealed)


async def _store(
    connection: AsyncConnection,
    recorder: Recorder,
    request: AttachRequest,
    sealed_file: _SealedFile,
    files: FileStore,
) -> dict[str, Any]:
    """The file to the server's disk, then its row; the caller removes the file if the row fails."""
    with recorder.step(StepKind.STORE):
        await asyncio.to_thread(files.write, sealed_file.attachment_id, sealed_file.sealed)
        entry_id = await _keep_entry(connection, request)
        await connection.execute(
            attachments.insert().values(
                attachment_id=sealed_file.attachment_id,
                request_id=recorder.request_id,
                entry_id=entry_id,
                owner_kind=sealed_file.owner.kind,
                owner_id=sealed_file.owner.owner_id,
                document_type=request.document_type,
                media_type=sealed_file.media_type,
                size_bytes=sealed_file.size_bytes,
                created_at=datetime.now(UTC),
            )
        )
    return {
        "request_id": str(recorder.request_id),
        "attachment_id": str(sealed_file.attachment_id),
        "status": "attached",
    }


async def _remember(
    connection: AsyncConnection, idempotency_key: str, response: dict[str, Any]
) -> None:
    await remember_result(connection, idempotency_key, uuid.UUID(response["request_id"]), response)


async def attach(
    engine: AsyncEngine, request: AttachRequest, keys: AttachKeys, files: FileStore
) -> dict[str, Any]:
    """Returns the result; a refusal comes back as {"status": "refused", "reason": ...}."""
    admission = request.admission
    recorder = Recorder(
        admission.user_id, admission.business_id, RequestKind.ATTACH, request.document_type
    )
    uncommitted_file: uuid.UUID | None = None
    try:
        async with engine.begin() as connection:
            with recorder.step(StepKind.GATE):
                repeat = await admit(connection, admission, keys.caller_key)
            if repeat is not None:
                return repeat
            await _check_room(connection, request)
            sealed_file = await _seal_file(connection, recorder, request, keys)
            uncommitted_file = sealed_file.attachment_id
            response = await _store(connection, recorder, request, sealed_file, files)
            assert admission.idempotency_key is not None  # checked by G1
            await _remember(connection, admission.idempotency_key, response)
            await recorder.save(connection, recorder.request_record(RequestStatus.SUCCEEDED))
        uncommitted_file = None  # the row is committed, so the file is now its
        return response
    except (RefusedError, FileRefusedError) as refusal:
        return await _record_refusal(engine, recorder, refusal)
    except IntegrityError:
        # Usually the same idempotency key arriving twice at once: the other one won, so
        # return its result. Any other integrity error has no first result: raise it as is.
        first = await _first_result(engine, admission)
        if first is None:
            raise
        return first
    finally:
        # A file whose row never committed belongs to no one: remove it.
        if uncommitted_file is not None:
            files.delete(uncommitted_file)


async def _record_refusal(
    engine: AsyncEngine, recorder: Recorder, refusal: RefusedError | FileRefusedError
) -> dict[str, Any]:
    async with engine.begin() as connection:
        await recorder.save(
            connection, recorder.request_record(RequestStatus.REFUSED, refusal.reason)
        )
    return {
        "request_id": str(recorder.request_id),
        "status": "refused",
        "reason": refusal.reason.value,
    }


async def _first_result(engine: AsyncEngine, admission: Admission) -> dict[str, Any] | None:
    async with engine.connect() as connection:
        stored = await connection.scalar(
            idempotency_keys.select()
            .with_only_columns(idempotency_keys.c.response)
            .where(idempotency_keys.c.idempotency_key == admission.idempotency_key)
        )
    return dict(stored) if stored is not None else None
