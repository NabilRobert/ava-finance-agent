"""The entries tool: an owner's entries, filtered, with totals worked out in SQL (A5, A9).

The model never writes SQL and never chooses whose entries it sees: the owner
comes from the request, and every query is filtered by it. Totals are sums in
the database, because a model adding numbers gets sums wrong.
"""

import uuid
from dataclasses import dataclass, field
from datetime import date

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.tables import attachments, ledger_entries
from ava.metadata.records import Owner
from ava.metadata.vocabulary import OwnerKind

MAX_ENTRY_ROWS = 50  # enough to answer; more would flood the prompt


@dataclass(frozen=True)
class EntryQuery:
    date_from: date | None = None
    date_to: date | None = None
    name_contains: str | None = None


@dataclass(frozen=True)
class EntrySearch:
    rows: list[dict[str, object]]
    # Minor units per currency, over every matching entry, not only the rows shown.
    totals_by_currency: dict[str, int] = field(default_factory=dict[str, int])
    is_truncated: bool = False


def _owned_by(owner: Owner) -> ColumnElement[bool]:
    if owner.kind == OwnerKind.BUSINESS:
        return ledger_entries.c.business_id == owner.owner_id
    return ledger_entries.c.user_id == owner.owner_id


def _filters(owner: Owner, query: EntryQuery) -> list[ColumnElement[bool]]:
    conditions = [_owned_by(owner)]
    if query.date_from is not None:
        conditions.append(ledger_entries.c.occurred_on >= query.date_from)
    if query.date_to is not None:
        conditions.append(ledger_entries.c.occurred_on <= query.date_to)
    if query.name_contains:
        conditions.append(
            ledger_entries.c.transaction_name.icontains(query.name_contains, autoescape=True)
        )
    return conditions


async def find_entries(connection: AsyncConnection, owner: Owner, query: EntryQuery) -> EntrySearch:
    conditions = _filters(owner, query)
    columns = (
        ledger_entries.c.entry_id,
        ledger_entries.c.transaction_name,
        ledger_entries.c.amount_minor,
        ledger_entries.c.currency,
        ledger_entries.c.occurred_on,
    )
    listing = select(*columns).where(*conditions).order_by(ledger_entries.c.occurred_on.desc())
    rows = (await connection.execute(listing.limit(MAX_ENTRY_ROWS + 1))).mappings().all()
    totals = await connection.execute(
        select(ledger_entries.c.currency, func.sum(ledger_entries.c.amount_minor))
        .where(*conditions)
        .group_by(ledger_entries.c.currency)
    )
    return EntrySearch(
        rows=[dict(row) for row in rows[:MAX_ENTRY_ROWS]],
        totals_by_currency={currency: int(total) for currency, total in totals.all()},
        is_truncated=len(rows) > MAX_ENTRY_ROWS,
    )


async def photos_for(
    connection: AsyncConnection, owner: Owner, entry_ids: list[uuid.UUID]
) -> list[dict[str, object]]:
    """Ids of the owner's files attached to these entries; never the files themselves (A3)."""
    result = await connection.execute(
        select(
            attachments.c.attachment_id, attachments.c.entry_id, attachments.c.document_type
        ).where(
            attachments.c.owner_kind == owner.kind,
            attachments.c.owner_id == owner.owner_id,
            attachments.c.entry_id.in_(entry_ids),
        )
    )
    return [dict(row) for row in result.mappings()]
