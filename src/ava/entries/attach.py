"""Attaching a file to an entry (A1-A3): gate, check, shrink, encrypt, store.

The sealed file goes to the server's disk (src/ava/entries/file_store.py, D18) and its
row to Postgres; a file whose row doesn't commit is removed again. The disk's floor and
the owner's daily quota come first (src/ava/entries/receipt_room.py, D68).

No model is involved (D10), so this takes milliseconds and runs in the request.
Every attempt is recorded as metadata, refusals included.
"""

import asyncio
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime

from sqlalchemy import and_, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from ava.api.ledger_models import AttachedResponse
from ava.content.tables import attachments, ledger_entries
from ava.crypto import Sealed, owner_data_key, seal
from ava.entries.file_store import FileStore
from ava.entries.files import MAX_FILES_PER_ENTRY, WEBP, FileRefusedError, check_file, shrink_image
from ava.entries.receipt_room import check_disk, check_quota
from ava.limits.rate_limits import PersonLimits
from ava.metadata.records import Owner
from ava.metadata.vocabulary import (
    DocumentType,
    ErrorType,
    RefusalReason,
    RequestKind,
    RequestStatus,
    StepKind,
)
from ava.plans.admission import admit_receipt, plan_that_applies
from ava.request.gates import Admission, RefusedError, admit, first_result, remember_result
from ava.request.owners import owner_of
from ava.request.recorded import failed, refused
from ava.request.recording import Recorder, StepFailedError

STORE_FAILED = "the file couldn't be saved on the server: try again in a while"


@dataclass(frozen=True)
class AttachRequest:
    admission: Admission
    document_type: DocumentType
    occurred_on: date
    file: bytes
    limits: PersonLimits | None = None  # the entry limit, for an attach that adds an entry
    plans_start_on: date | None = None  # the plans' receipts limit (D129); None: no plans


@dataclass(frozen=True)
class AttachKeys:
    caller_key: str
    master_key: bytes


async def _keep_entry(connection: AsyncConnection, request: AttachRequest) -> uuid.UUID:
    """Keeps a copy of the entry the file belongs to (stand-in for Project 9's ledger).

    A new entry counts against the person's entry limit (D38). One that already exists must
    be the caller's own, in the scope they asked in: a stranger's file on it would block its
    owner from ever deleting it.
    """
    admission = request.admission
    transaction = admission.transaction
    assert transaction is not None and transaction.entry_id is not None  # checked by G2
    added = await connection.execute(
        insert(ledger_entries)
        .values(
            entry_id=transaction.entry_id,
            user_id=None if admission.business_id else admission.user_id,
            business_id=admission.business_id,
            transaction_name=transaction.transaction_name,
            amount_minor=transaction.amount_minor,
            currency=transaction.currency,
            occurred_on=request.occurred_on,
        )
        .on_conflict_do_nothing()
    )
    if added.rowcount and request.limits is not None:
        await request.limits.admit_entry(admission.user_id)
    if not await _is_callers_entry(connection, admission, transaction.entry_id):
        raise RefusedError(RefusalReason.ENTRY_NOT_FOUND)
    return transaction.entry_id


async def _is_callers_entry(
    connection: AsyncConnection, admission: Admission, entry_id: uuid.UUID
) -> bool:
    if admission.business_id is None:
        owned = and_(
            ledger_entries.c.user_id == admission.user_id, ledger_entries.c.business_id.is_(None)
        )
    else:
        owned = ledger_entries.c.business_id == admission.business_id
    found = await connection.scalar(
        select(ledger_entries.c.entry_id).where(ledger_entries.c.entry_id == entry_id, owned)
    )
    return found is not None


async def _check_room(connection: AsyncConnection, request: AttachRequest) -> uuid.UUID:
    """Keeps the entry, then refuses a sixth receipt on it; returns the entry's id. The
    entry's row is locked first, so two files arriving at once are counted one after the
    other."""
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
    return entry_id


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
            # In a thread: decoding a 10 MB photo would hold up every other request.
            content, media_type = await asyncio.to_thread(shrink_image, content), WEBP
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
) -> AttachedResponse:
    """The file to the server's disk, then its row; the caller removes the file if the row fails."""
    transaction = request.admission.transaction
    assert transaction is not None and transaction.entry_id is not None  # checked by G2
    with recorder.step(StepKind.STORE):
        try:
            await asyncio.to_thread(files.write, sealed_file.attachment_id, sealed_file.sealed)
        except OSError as error:
            # The disk is full or its folder unusable. The file store is the database's other
            # half (D18), so this is infrastructure, as the rule labels read database_error.
            raise StepFailedError(ErrorType.DATABASE_ERROR) from error
        await connection.execute(
            attachments.insert().values(
                attachment_id=sealed_file.attachment_id,
                request_id=recorder.request_id,
                entry_id=transaction.entry_id,
                owner_kind=sealed_file.owner.kind,
                owner_id=sealed_file.owner.owner_id,
                document_type=request.document_type,
                media_type=sealed_file.media_type,
                size_bytes=sealed_file.size_bytes,
                created_at=datetime.now(UTC),
            )
        )
    return AttachedResponse(request_id=recorder.request_id, attachment_id=sealed_file.attachment_id)


async def _check_plan(connection: AsyncConnection, request: AttachRequest) -> None:
    """Refuses a receipt past the plan's for the month (D129). It runs in the transaction
    that saves this attach's request row, under the person's lock, so two photos at once
    can't both take the last one. The entry is already saved, so a refusal costs only the
    photo."""
    admission, starts_on = request.admission, request.plans_start_on
    if starts_on is None:
        return
    now = datetime.now(UTC)
    plan = await plan_that_applies(
        connection, admission.user_id, admission.business_id, now, starts_on
    )
    if plan is not None:
        await admit_receipt(connection, admission.user_id, plan, starts_on)


async def attach(
    engine: AsyncEngine, request: AttachRequest, keys: AttachKeys, files: FileStore
) -> dict[str, object]:
    """Returns the result as JSON: AttachedResponse's fields, the first copy's result for a
    repeat, or a refusal as {"status": "refused", "reason": ...} (ava/request/recorded.py).

    Typed as `dict[str, object]`, the shape the shared gate and recorder hand back, since
    the repeat and refusal results know no route's fields."""
    admission = request.admission
    recorder = Recorder(
        admission.user_id, admission.business_id, RequestKind.ATTACH, request.document_type
    )
    uncommitted_file: uuid.UUID | None = None
    try:
        async with engine.begin() as connection:
            with recorder.step(StepKind.GATE):
                repeat = await admit(
                    connection,
                    admission,
                    keys.caller_key,
                    RequestKind.ATTACH,
                    starts_on=request.plans_start_on,
                )
            if repeat is not None:
                return repeat
            check_disk(files)
            await _check_room(connection, request)
            await _check_plan(connection, request)
            sealed_file = await _seal_file(connection, recorder, request, keys)
            await check_quota(
                connection, sealed_file.owner, sealed_file.size_bytes, datetime.now(UTC)
            )
            uncommitted_file = sealed_file.attachment_id
            attached = await _store(connection, recorder, request, sealed_file, files)
            response = attached.model_dump(mode="json")
            await remember_result(
                connection, admission, RequestKind.ATTACH, recorder.request_id, response
            )
            await recorder.save(connection, recorder.request_record(RequestStatus.SUCCEEDED))
        uncommitted_file = None  # the row is committed, so the file is now its
        return response
    except (RefusedError, FileRefusedError) as refusal:
        return await refused(engine, recorder, refusal)
    except StepFailedError:
        return await failed(engine, recorder, STORE_FAILED)
    except IntegrityError:
        # Usually the same idempotency key arriving twice at once: the other one won, so
        # return its result. Any other integrity error has no first result: raise it as is.
        first = await first_result(engine, admission, RequestKind.ATTACH)
        if first is None:
            raise
        return first
    finally:
        # A file whose row never committed belongs to no one: remove it.
        if uncommitted_file is not None:
            files.delete_after_commit(uncommitted_file)
