"""Deleting an owner, with a grace period (A8, phase 4, section 7).

When the user asks, Ava stops using the owner's data at once: the gates
refuse them, their cached answers are deleted and nothing new is written.
After the 3-day grace period the data is really deleted: files, entries,
memberships, the cache, the Ask threads (D37), the owner's data key (so copies in
backups can't be read) and the metadata, with a deletion row for the pipeline. Until
then the user can undo it.

The files on disk are removed after their rows' transaction commits. If that
removal fails, what is left can't be read anyway: its key is already gone.
"""

import asyncio
import uuid
from datetime import datetime, timedelta

from sqlalchemy import ColumnElement, Table, and_, delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from ava.answer_cache import forget_answers, forget_owner
from ava.content.tables import (
    attachments,
    businesses,
    category_words,
    idempotency_keys,
    ledger_entries,
    owner_keys,
    pending_deletions,
    users,
)
from ava.file_store import FileStore
from ava.metadata.records import Owner
from ava.metadata.tables import requests
from ava.metadata.vocabulary import OwnerKind
from ava.metadata.writer import delete_owner_metadata

GRACE_PERIOD = timedelta(days=3)  # Arthur, 2026-12-04; 3 + 1 + 7 days fits the 14-day bar (N8)


async def request_deletion(connection: AsyncConnection, owner: Owner, now: datetime) -> datetime:
    """Starts the grace period; asking twice keeps the first deadline. Returns the deadline."""
    await forget_answers(connection, owner)
    await connection.execute(
        insert(pending_deletions)
        .values(
            owner_kind=owner.kind,
            owner_id=owner.owner_id,
            requested_at=now,
            delete_after=now + GRACE_PERIOD,
        )
        .on_conflict_do_nothing()
    )
    deadline = await connection.scalar(
        select(pending_deletions.c.delete_after).where(_is_owner(pending_deletions, owner))
    )
    if deadline is None:
        raise LookupError("the pending deletion vanished while it was being created")
    return deadline


async def cancel_deletion(connection: AsyncConnection, owner: Owner) -> bool:
    """Undoes a deletion during its grace period; False if there was none."""
    result = await connection.execute(
        delete(pending_deletions).where(_is_owner(pending_deletions, owner))
    )
    return result.rowcount > 0


def _is_owner(table: Table, owner: Owner) -> ColumnElement[bool]:
    return and_(table.c.owner_kind == owner.kind, table.c.owner_id == owner.owner_id)


async def _delete_content(connection: AsyncConnection, owner: Owner) -> list[uuid.UUID]:
    """Deletes the owner's rows; returns the attachment ids whose files to remove."""
    owned_requests = select(requests.c.request_id)
    if owner.kind == OwnerKind.USER:
        entry_owner = ledger_entries.c.user_id == owner.owner_id
        owned_requests = owned_requests.where(
            requests.c.user_id == owner.owner_id, requests.c.business_id.is_(None)
        )
        await connection.execute(
            delete(users).where(users.c.user_id == owner.owner_id)
        )  # memberships cascade
    else:
        entry_owner = ledger_entries.c.business_id == owner.owner_id
        owned_requests = owned_requests.where(requests.c.business_id == owner.owner_id)
        await connection.execute(
            delete(businesses).where(businesses.c.business_id == owner.owner_id)
        )
    await connection.execute(
        delete(idempotency_keys).where(idempotency_keys.c.request_id.in_(owned_requests))
    )
    deleted_files = await connection.scalars(
        delete(attachments)
        .where(_is_owner(attachments, owner))
        .returning(attachments.c.attachment_id)
    )
    attachment_ids = list(deleted_files.all())
    await connection.execute(delete(ledger_entries).where(entry_owner))
    # The words they taught Ava come from their entries' names (D31).
    await connection.execute(delete(category_words).where(_is_owner(category_words, owner)))
    # After the entries: deleting them raised the owner's data version again.
    await forget_owner(connection, owner)
    # Destroying the key makes the files unreadable everywhere, backups included.
    await connection.execute(delete(owner_keys).where(_is_owner(owner_keys, owner)))
    return attachment_ids


async def purge_due_deletions(engine: AsyncEngine, now: datetime, files: FileStore) -> int:
    """Deletes every owner whose grace period is over; one transaction each. Returns how many."""
    async with engine.connect() as connection:
        due = (
            await connection.execute(
                select(pending_deletions.c.owner_kind, pending_deletions.c.owner_id).where(
                    pending_deletions.c.delete_after <= now
                )
            )
        ).all()
    for owner_kind, owner_id in due:
        owner = Owner(kind=owner_kind, owner_id=owner_id)
        async with engine.begin() as connection:
            attachment_ids = await _delete_content(connection, owner)
            await delete_owner_metadata(connection, owner, now)
            await connection.execute(
                delete(pending_deletions).where(_is_owner(pending_deletions, owner))
            )
        for attachment_id in attachment_ids:
            await asyncio.to_thread(files.delete, attachment_id)
    return len(due)
