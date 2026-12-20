"""The receipts kept with entries (D32): listed beside them, opened for their owner, deleted.

A receipt is an attachment (src/ava/entries/attach.py). The list only says that one exists and
what kind it is; the bytes are opened only when the owner asks for that one file, and
only after checking it is theirs. No original file name is kept (D18), so a download is
named after the entry's date.
"""

import asyncio
import uuid
from collections import defaultdict
from dataclasses import dataclass
from datetime import date

from cryptography.exceptions import InvalidTag
from sqlalchemy import ColumnElement, delete, select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.tables import attachments, ledger_entries
from ava.crypto import Sealed, open_sealed, owner_data_key
from ava.entries.file_store import FileStore
from ava.entries.files import PDF
from ava.metadata.records import Owner

EXTENSIONS = {PDF: "pdf", "image/webp": "webp"}  # what attach.py stores: PDFs, images as WebP


@dataclass(frozen=True)
class OpenedReceipt:
    content: bytes
    media_type: str
    file_name: str


def _is_owners(owner: Owner) -> tuple[ColumnElement[bool], ColumnElement[bool]]:
    return attachments.c.owner_kind == owner.kind, attachments.c.owner_id == owner.owner_id


async def receipts_for(
    connection: AsyncConnection, owner: Owner, entry_ids: list[uuid.UUID]
) -> dict[uuid.UUID, list[dict[str, object]]]:
    """Each entry's receipts, oldest first: what they are, never what they say."""
    rows = await connection.execute(
        select(
            attachments.c.attachment_id,
            attachments.c.entry_id,
            attachments.c.media_type,
            attachments.c.size_bytes,
            attachments.c.created_at,
        )
        .where(*_is_owners(owner), attachments.c.entry_id.in_(entry_ids))
        .order_by(attachments.c.created_at)
    )
    by_entry: dict[uuid.UUID, list[dict[str, object]]] = defaultdict(list)
    for row in rows.mappings():
        by_entry[row["entry_id"]].append(dict(row))
    return by_entry


def file_name(occurred_on: date, media_type: str) -> str:
    return f"struk-{occurred_on.isoformat()}.{EXTENSIONS.get(media_type, 'bin')}"


class DamagedFileError(Exception):
    """A receipt's sealed file is on disk but doesn't open: cut short, or changed."""


def open_damaged_or_not(data_key: bytes, sealed: Sealed, attachment_id: uuid.UUID) -> bytes:
    try:
        return open_sealed(data_key, sealed, attachment_id.bytes)
    except (InvalidTag, ValueError) as error:  # ValueError: too short to hold its nonce
        raise DamagedFileError(str(attachment_id)) from error


async def open_receipt(
    connection: AsyncConnection,
    owner: Owner,
    attachment_id: uuid.UUID,
    master_key: bytes,
    files: FileStore,
) -> OpenedReceipt | None:
    """The owner's receipt, opened with their data key; None if it isn't theirs.

    Raises FileNotFoundError when the row exists but the file is gone from the disk, and
    DamagedFileError when the file is there but can't be opened.
    """
    found = (
        await connection.execute(
            select(attachments.c.media_type, ledger_entries.c.occurred_on)
            .join(ledger_entries, ledger_entries.c.entry_id == attachments.c.entry_id)
            .where(attachments.c.attachment_id == attachment_id, *_is_owners(owner))
        )
    ).first()
    if found is None:
        return None
    data_key = await owner_data_key(connection, master_key, owner)
    sealed = await asyncio.to_thread(files.read, attachment_id)
    content = open_damaged_or_not(data_key, sealed, attachment_id)
    return OpenedReceipt(content, found.media_type, file_name(found.occurred_on, found.media_type))


async def delete_receipt(
    connection: AsyncConnection, owner: Owner, attachment_id: uuid.UUID
) -> bool:
    """Deletes the row; the caller removes the file after commit. False if not theirs."""
    removed = await connection.execute(
        delete(attachments)
        .where(attachments.c.attachment_id == attachment_id, *_is_owners(owner))
        .returning(attachments.c.attachment_id)
    )
    return removed.first() is not None
