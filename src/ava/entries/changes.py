"""Changing or deleting a saved entry (D32), from the web's list or its edit drawer.

Only the owner's own entries: every statement is filtered by the owner, so another
person's entry id finds nothing. A changed category can teach Ava the entry's words
(D31), as a draft's change does. Deleting an entry deletes its receipts too: their rows
go here, and the caller removes their files once the transaction has committed.
The answer cache notices both through the triggers on these tables (D24).
"""

import uuid
from dataclasses import dataclass
from datetime import date, time

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.api.ledger_models import EntryResponse
from ava.content.tables import attachments, ledger_entries
from ava.entries.categories import remember_category
from ava.entries.custom_categories import choices_for
from ava.entries.search import ENTRY_COLUMNS, owned_by
from ava.metadata.records import Owner
from ava.metadata.vocabulary import EntryDirection
from ava.parsing.amount import Currency
from ava.parsing.home_currency import MAX_ENTRY_BY_CURRENCY
from ava.parsing.sensitive import looks_sensitive


@dataclass(frozen=True)
class EntryChanges:
    """What the person changed; None keeps the saved value."""

    transaction_name: str | None = None
    amount_minor: int | None = None
    occurred_on: date | None = None
    direction: EntryDirection | None = None
    category: str | None = None
    # "Ingat untuk …": file the entry's words under the new category for next time (D31).
    remember_category: bool = False
    occurred_time: time | None = None


class EntryProblemError(Exception):
    """A change that can't go ahead; `status` is what the caller is told."""

    def __init__(self, status: str) -> None:
        super().__init__(status)
        self.status = status


async def saved_entry(
    connection: AsyncConnection, owner: Owner, entry_id: uuid.UUID
) -> EntryResponse | None:
    """The owner's entry, locked until the transaction ends; None if there's no such entry."""
    found = await connection.execute(
        select(*ENTRY_COLUMNS)
        .where(ledger_entries.c.entry_id == entry_id, owned_by(owner))
        .with_for_update()
    )
    row = found.first()
    return None if row is None else EntryResponse.model_validate(row, from_attributes=True)


def _category_after(
    current: EntryResponse, changes: EntryChanges, choices: tuple[str, ...]
) -> str | None:
    """The category the entry ends with, from the categories its direction allows (the
    built-ins and the owner's own). One that no longer fits a changed direction is dropped,
    so the list asks for a new one ("Pilih kategori")."""
    if changes.category is not None:
        if changes.category not in choices:
            raise EntryProblemError("unknown_category")
        return changes.category
    if current.category in choices:
        return current.category
    return None


async def change_entry(
    connection: AsyncConnection, owner: Owner, entry_id: uuid.UUID, changes: EntryChanges
) -> EntryResponse:
    """Saves the changes; returns the entry as the list shows it."""
    current = await saved_entry(connection, owner, entry_id)
    if current is None:
        raise EntryProblemError("entry_not_found")
    direction = changes.direction or current.direction
    choices = await choices_for(connection, owner, direction)
    amount = changes.amount_minor or current.amount_minor
    if amount > MAX_ENTRY_BY_CURRENCY[Currency(current.currency)]:
        raise EntryProblemError("amount_out_of_range")  # ¥10,000,000 for yen (D39)
    # As a new draft's message is checked (drafts.py): no card number in a new name (bug 124).
    if changes.transaction_name is not None and looks_sensitive(changes.transaction_name):
        raise EntryProblemError("sensitive_number")
    transaction_name = changes.transaction_name or current.transaction_name
    category = _category_after(current, changes, choices)
    values: dict[str, object] = {
        "transaction_name": transaction_name,
        "amount_minor": amount,
        "occurred_on": changes.occurred_on or current.occurred_on,
        "direction": direction,
        "category": category,
        "edited_at": func.now(),  # shown as "edited" beside the entry
    }
    if changes.occurred_time is not None:  # the listed time is text: only a new one is written
        values["occurred_time"] = changes.occurred_time
    await connection.execute(
        update(ledger_entries).where(ledger_entries.c.entry_id == entry_id).values(**values)
    )
    if changes.remember_category and category is not None:
        await remember_category(connection, owner, transaction_name, category)
    changed = await connection.execute(
        select(*ENTRY_COLUMNS).where(ledger_entries.c.entry_id == entry_id)
    )
    return EntryResponse.model_validate(changed.one(), from_attributes=True)


async def delete_entry(
    connection: AsyncConnection, owner: Owner, entry_id: uuid.UUID
) -> list[uuid.UUID]:
    """Deletes the entry and its receipts' rows; returns the files to remove after commit."""
    if await saved_entry(connection, owner, entry_id) is None:
        raise EntryProblemError("entry_not_found")
    # Every file on the entry, whoever attached it: the rows would go with the entry
    # anyway (the foreign key cascades), and a file without a row is never found again.
    removed = await connection.execute(
        delete(attachments)
        .where(attachments.c.entry_id == entry_id)
        .returning(attachments.c.attachment_id)
    )
    attachment_ids = list(removed.scalars().all())
    await connection.execute(delete(ledger_entries).where(ledger_entries.c.entry_id == entry_id))
    return attachment_ids
