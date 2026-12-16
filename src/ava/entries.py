"""The entries tool: an owner's entries, filtered, with totals worked out in SQL (A5, A9).

The model never writes SQL and never chooses whose entries it sees: the owner
comes from the request, and every query is filtered by it. Totals are sums in
the database, because a model adding numbers gets sums wrong.
"""

import uuid
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.tables import attachments, ledger_entries
from ava.metadata.records import Owner
from ava.metadata.vocabulary import EntryDirection, OwnerKind

MAX_ENTRY_ROWS = 50  # enough to answer; more would flood the prompt
# What a listed entry shows, for the model's tool and the web's list alike.
ENTRY_COLUMNS = (
    ledger_entries.c.entry_id,
    ledger_entries.c.transaction_name,
    ledger_entries.c.amount_minor,
    ledger_entries.c.currency,
    ledger_entries.c.occurred_on,
    # "19:30" as text, the way every caller shows it; empty on entries from before 0028.
    func.to_char(ledger_entries.c.occurred_time, "HH24:MI").label("occurred_time"),
    ledger_entries.c.direction,
    ledger_entries.c.category,
    ledger_entries.c.saved_at,
    ledger_entries.c.edited_at,
)
# Shown to people, not needed by the model: left out of its tool results to save tokens.
PEOPLE_ONLY_COLUMNS = ("saved_at", "edited_at")


@dataclass(frozen=True)
class EntryQuery:
    date_from: date | None = None
    date_to: date | None = None
    name_contains: str | None = None
    direction: EntryDirection | None = None
    # For "my biggest expenses": newest first, a month of more than MAX_ENTRY_ROWS entries
    # could leave its biggest out of what the model is shown.
    biggest_first: bool = False


@dataclass(frozen=True)
class EntrySearch:
    rows: list[dict[str, object]]
    # Minor units per direction, then per currency, over every matching entry, not only
    # the rows shown: {"spending": {"IDR": 350000}, "income": {...}}.
    totals: dict[str, dict[str, int]] = field(default_factory=dict[str, dict[str, int]])
    is_truncated: bool = False

    def as_tool_result(self) -> dict[str, object]:
        """What the model sees, in-process or over MCP: ids as strings, dates as ISO."""
        return {
            "entries": [_for_the_model(row) for row in self.rows],
            "totals_minor_units": self.totals,
            "is_truncated": self.is_truncated,
        }


def _for_the_model(row: dict[str, object]) -> dict[str, object]:
    kept = {name: value for name, value in row.items() if name not in PEOPLE_ONLY_COLUMNS}
    return {**kept, "entry_id": str(row["entry_id"])}


def owned_by(owner: Owner) -> ColumnElement[bool]:
    if owner.kind == OwnerKind.BUSINESS:
        return ledger_entries.c.business_id == owner.owner_id
    return ledger_entries.c.user_id == owner.owner_id


def _filters(owner: Owner, query: EntryQuery) -> list[ColumnElement[bool]]:
    conditions = [owned_by(owner)]
    if query.date_from is not None:
        conditions.append(ledger_entries.c.occurred_on >= query.date_from)
    if query.date_to is not None:
        conditions.append(ledger_entries.c.occurred_on <= query.date_to)
    if query.name_contains:
        conditions.append(
            ledger_entries.c.transaction_name.icontains(query.name_contains, autoescape=True)
        )
    if query.direction is not None:
        conditions.append(ledger_entries.c.direction == query.direction)
    return conditions


def _order_of(query: EntryQuery) -> list[ColumnElement[object]]:
    # Latest in the day first; the id breaks ties, so a changed row keeps its place.
    newest_first: list[ColumnElement[object]] = [
        ledger_entries.c.occurred_on.desc(),
        ledger_entries.c.occurred_time.desc().nulls_last(),
        ledger_entries.c.entry_id,
    ]
    if not query.biggest_first:
        return newest_first
    # Rupiah and yen are both whole units, so ¥30.000 is a smaller number than Rp100.000
    # though worth far more. Ranking within each currency and taking the ranks in turn
    # shows every currency's biggest; the model compares them across currencies.
    rank_in_currency = func.row_number().over(
        partition_by=ledger_entries.c.currency,
        order_by=[ledger_entries.c.amount_minor.desc(), *newest_first],
    )
    return [rank_in_currency, ledger_entries.c.amount_minor.desc(), *newest_first]


async def find_entries(
    connection: AsyncConnection, owner: Owner, query: EntryQuery, limit: int = MAX_ENTRY_ROWS
) -> EntrySearch:
    """The newest `limit` matching entries (or the biggest, if asked), and totals over all."""
    conditions = _filters(owner, query)
    listing = select(*ENTRY_COLUMNS).where(*conditions).order_by(*_order_of(query))
    rows = (await connection.execute(listing.limit(limit + 1))).mappings().all()
    sums = await connection.execute(
        select(
            ledger_entries.c.direction,
            ledger_entries.c.currency,
            func.sum(ledger_entries.c.amount_minor),
        )
        .where(*conditions)
        .group_by(ledger_entries.c.direction, ledger_entries.c.currency)
    )
    totals: dict[str, dict[str, int]] = {}
    for direction, currency, total in sums.all():
        totals.setdefault(str(direction), {})[currency] = int(total)
    return EntrySearch(
        rows=[dict(row) for row in rows[:limit]],
        totals=totals,
        is_truncated=len(rows) > limit,
    )


def entry_ids_from(values: Iterable[object]) -> list[uuid.UUID]:
    """The entry ids among what a model sent. One it made up ("entry-12", "") is skipped,
    not fatal: a bad id raised ValueError and the whole answer failed."""
    parsed: list[uuid.UUID] = []
    for value in values:
        try:
            parsed.append(uuid.UUID(str(value)))
        except ValueError:
            continue
    return parsed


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


async def monthly_totals(
    connection: AsyncConnection, owner: Owner, since: date
) -> list[dict[str, object]]:
    """Sums per month, direction and currency from `since` on, for the web's chart."""
    month = func.date_trunc("month", ledger_entries.c.occurred_on).label("month")
    result = await connection.execute(
        select(
            month,
            ledger_entries.c.direction,
            ledger_entries.c.currency,
            func.sum(ledger_entries.c.amount_minor),
        )
        .where(owned_by(owner), ledger_entries.c.occurred_on >= since)
        .group_by(month, ledger_entries.c.direction, ledger_entries.c.currency)
        .order_by(month, ledger_entries.c.direction, ledger_entries.c.currency)
    )
    return [
        {
            "month": first_day.strftime("%Y-%m"),
            "direction": str(direction),
            "currency": currency,
            "total_minor": int(total),
        }
        for first_day, direction, currency, total in result.all()
    ]
