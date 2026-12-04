"""Attaching a file to an entry (A1-A3): gate, check, shrink, encrypt, store.

No model is involved (D10), so this takes milliseconds and runs in the request.
Every attempt is recorded as metadata, refusals included.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from ava.content.tables import attachments, idempotency_keys, ledger_entries
from ava.crypto import owner_data_key, seal
from ava.files import WEBP, FileRefusedError, check_file, shrink_image
from ava.gates import Admission, RefusedError, admit
from ava.metadata.records import Owner
from ava.metadata.vocabulary import DocumentType, OwnerKind, RequestKind, RequestStatus, StepKind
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


def owner_of(admission: Admission) -> Owner:
    """A business request's records belong to the business, others to the person (I2)."""
    if admission.business_id is not None:
        return Owner(kind=OwnerKind.BUSINESS, owner_id=admission.business_id)
    return Owner(kind=OwnerKind.USER, owner_id=admission.user_id)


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


async def _store(
    connection: AsyncConnection, recorder: Recorder, request: AttachRequest, keys: AttachKeys
) -> dict[str, Any]:
    with recorder.step(StepKind.CHECK_FILE):
        checked = check_file(request.file)
    content, media_type = checked.content, checked.media_type
    if media_type.startswith("image/"):
        with recorder.step(StepKind.SHRINK):
            content, media_type = shrink_image(content), WEBP
    attachment_id, owner = uuid.uuid4(), owner_of(request.admission)
    with recorder.step(StepKind.ENCRYPT):
        sealed = seal(
            await owner_data_key(connection, keys.master_key, owner), content, attachment_id.bytes
        )
    with recorder.step(StepKind.STORE):
        entry_id = await _keep_entry(connection, request)
        await connection.execute(
            attachments.insert().values(
                attachment_id=attachment_id,
                request_id=recorder.request_id,
                entry_id=entry_id,
                owner_kind=owner.kind,
                owner_id=owner.owner_id,
                document_type=request.document_type,
                media_type=media_type,
                size_bytes=len(content),
                nonce=sealed.nonce,
                ciphertext=sealed.ciphertext,
                created_at=datetime.now(UTC),
            )
        )
    return {
        "request_id": str(recorder.request_id),
        "attachment_id": str(attachment_id),
        "status": "attached",
    }


async def _remember(
    connection: AsyncConnection, idempotency_key: str, response: dict[str, Any]
) -> None:
    await connection.execute(
        idempotency_keys.insert().values(
            idempotency_key=idempotency_key,
            request_id=uuid.UUID(response["request_id"]),
            response=response,
            created_at=datetime.now(UTC),
        )
    )


async def attach(engine: AsyncEngine, request: AttachRequest, keys: AttachKeys) -> dict[str, Any]:
    """Returns the result; a refusal comes back as {"status": "refused", "reason": ...}."""
    admission = request.admission
    recorder = Recorder(
        admission.user_id, admission.business_id, RequestKind.ATTACH, request.document_type
    )
    try:
        async with engine.begin() as connection:
            with recorder.step(StepKind.GATE):
                repeat = await admit(connection, admission, keys.caller_key)
            if repeat is not None:
                return repeat
            response = await _store(connection, recorder, request, keys)
            assert admission.idempotency_key is not None  # checked by G1
            await _remember(connection, admission.idempotency_key, response)
            await recorder.save(connection, recorder.request_record(RequestStatus.SUCCEEDED))
            return response
    except (RefusedError, FileRefusedError) as refusal:
        return await _record_refusal(engine, recorder, refusal)
    except IntegrityError:
        # The same idempotency key arrived twice at once: the other one won; return its result.
        return await _first_result(engine, admission)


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


async def _first_result(engine: AsyncEngine, admission: Admission) -> dict[str, Any]:
    async with engine.connect() as connection:
        stored = await connection.scalar(
            idempotency_keys.select()
            .with_only_columns(idempotency_keys.c.response)
            .where(idempotency_keys.c.idempotency_key == admission.idempotency_key)
        )
    if stored is None:
        raise RuntimeError("an integrity error without a stored first result")
    return dict(stored)
