"""What the Catatan and Per bulan tabs are drawn from (sheet 2.1, section 2): the person's own
entries from 1 January of last year, in their time zone (D43), newest first.

People only (D51): an entry of a business the person belongs to has no `user_id`, so it is
never read here. The receipt is a mark, never the file. The connection must already be
scoped to the person: entries and attachments sit behind row-level security.
"""

import uuid
from datetime import date, time

from sqlalchemy import Row, Select, exists, select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.chat_tables import ChatChannel
from ava.content.tables import attachments, ledger_entries
from ava.metadata.vocabulary import EntryDirection
from ava.sheet.render.view import EntriesView, EntryRow

YEARS_SHOWN = 2  # this year and last (section 2: about 1.4 MB a write for a heavy logger)
MONTHS_PER_YEAR = 12

# What `_entries_since` selects, in its order: occurred_on, occurred_time (empty on older
# entries), transaction_name, category, direction, amount_minor, currency, source (empty
# before D63) and whether the entry has a receipt. A plain alias, not `type`: the signatures
# unpack it (`Select[*EntryColumns]`), which Python evaluates, and a `type` alias can't be.
EntryColumns = tuple[
    date, time | None, str, str | None, EntryDirection, int, str, ChatChannel | None, bool
]


def window_start(today: date) -> date:
    return date(today.year - (YEARS_SHOWN - 1), 1, 1)


def months_back_from(today: date, since: date) -> list[date]:
    """The first of every month from today's back to `since`'s, newest first."""
    months: list[date] = []
    month = date(today.year, today.month, 1)
    while month >= since:
        months.append(month)
        before = month.year * MONTHS_PER_YEAR + month.month - 2
        month = date(before // MONTHS_PER_YEAR, before % MONTHS_PER_YEAR + 1, 1)
    return months


def currencies_home_first(rows: list[EntryRow], home: str) -> list[str]:
    """Each currency once, home first, then the rest by code (D39: never mixed)."""
    others = sorted({row.currency for row in rows} - {home})
    has_home = any(row.currency == home for row in rows)
    return ([home] if has_home else []) + others


def _entries_since(user_id: uuid.UUID, since: date) -> Select[*EntryColumns]:
    """The person's own entries from `since`, newest first, each with whether it has a
    receipt."""
    has_receipt = exists().where(attachments.c.entry_id == ledger_entries.c.entry_id)
    return (
        select(
            ledger_entries.c.occurred_on,
            ledger_entries.c.occurred_time,
            ledger_entries.c.transaction_name,
            ledger_entries.c.category,
            ledger_entries.c.direction,
            ledger_entries.c.amount_minor,
            ledger_entries.c.currency,
            ledger_entries.c.source,
            has_receipt.label("has_receipt"),
        )
        .where(
            ledger_entries.c.user_id == user_id,
            ledger_entries.c.business_id.is_(None),
            ledger_entries.c.occurred_on >= since,
        )
        .order_by(
            ledger_entries.c.occurred_on.desc(),
            ledger_entries.c.occurred_time.desc().nulls_last(),
            ledger_entries.c.saved_at.desc().nulls_last(),
            ledger_entries.c.entry_id,
        )
    )


def _entry_row(row: Row[*EntryColumns]) -> EntryRow:
    return EntryRow(
        occurred_on=row.occurred_on,
        occurred_time=row.occurred_time,
        name=row.transaction_name,
        category=row.category,
        direction=EntryDirection(row.direction),
        amount_minor=row.amount_minor,
        currency=row.currency,
        has_receipt=bool(row.has_receipt),
        source=None if row.source is None else ChatChannel(row.source),
    )


async def read_entries(
    connection: AsyncConnection,
    user_id: uuid.UUID,
    home: str,
    today: date,
    tab_ids: tuple[int, int],
) -> EntriesView:
    since = window_start(today)
    found = await connection.execute(_entries_since(user_id, since))
    rows = [_entry_row(row) for row in found.all()]
    return EntriesView(
        entries_tab_id=tab_ids[0],
        monthly_tab_id=tab_ids[1],
        since=since,
        months=months_back_from(today, since),
        currencies=currencies_home_first(rows, home),
        rows=rows,
    )
