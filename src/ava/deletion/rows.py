"""The rows an owner's deletion removes (A8, D38): the account or business, its entries,
files' rows, taught words, categories, cached answers and the owner's data key. One
transaction's worth, run by `src/ava/deletion/owners.py` after the grace period; the caller
removes the files from disk once it commits.
"""

import uuid

from sqlalchemy import ColumnElement, Table, and_, delete, select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.ask.answer_cache import forget_owner
from ava.content.category_tables import custom_categories
from ava.content.fix_tables import entry_fixes
from ava.content.tables import (
    attachments,
    businesses,
    category_words,
    idempotency_keys,
    ledger_entries,
    owner_keys,
    users,
)
from ava.metadata.records import Owner
from ava.metadata.tables import requests
from ava.metadata.vocabulary import OwnerKind


def rows_of(table: Table, owner: Owner) -> ColumnElement[bool]:
    """A table's rows that belong to the owner, for tables keyed by owner kind and id."""
    return and_(table.c.owner_kind == owner.kind, table.c.owner_id == owner.owner_id)


async def delete_owner_rows(connection: AsyncConnection, owner: Owner) -> list[uuid.UUID]:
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
        # The business keeps its entries and the admin's fixes to them, not who the member
        # was (bug 35); their own fixes go with their entries below.
        await connection.execute(
            update(entry_fixes)
            .where(entry_fixes.c.user_id == owner.owner_id, entry_fixes.c.business_id.is_not(None))
            .values(user_id=None)
        )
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
        .where(rows_of(attachments, owner))
        .returning(attachments.c.attachment_id)
    )
    attachment_ids = list(deleted_files.all())
    await connection.execute(delete(ledger_entries).where(entry_owner))
    # The words they taught Ava come from their entries' names (D31).
    await connection.execute(delete(category_words).where(rows_of(category_words, owner)))
    # And the categories they made (D60).
    await connection.execute(delete(custom_categories).where(rows_of(custom_categories, owner)))
    # After the entries: deleting them raised the owner's data version again.
    await forget_owner(connection, owner)
    # Destroying the key makes the files left in Ava unreadable. A backup keeps its own
    # copy of the key until it expires within 7 days (D121).
    await connection.execute(delete(owner_keys).where(rows_of(owner_keys, owner)))
    return attachment_ids
