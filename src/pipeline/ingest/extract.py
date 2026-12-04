"""Reads one page of a metadata table, in (updated_at, key) order.

Keyset paging ("after this updated_at and key") rather than OFFSET: rows that
share an updated_at are never skipped or read twice at a page boundary, and
each page costs the same however deep into the table it is.
"""

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import Table, select, tuple_
from sqlalchemy.ext.asyncio import AsyncConnection

from pipeline.ingest.sources import key_column

PAGE_SIZE = 5000


@dataclass(frozen=True)
class Window:
    """Rows with lower < updated_at <= upper; no upper means "up to now"."""

    lower: datetime
    upper: datetime | None = None


@dataclass(frozen=True)
class Position:
    """The last row of the previous page."""

    updated_at: datetime
    key: object


async def fetch_page(
    connection: AsyncConnection,
    table: Table,
    window: Window,
    after: Position | None,
    page_size: int = PAGE_SIZE,
) -> list[dict[str, object]]:
    key = key_column(table)
    query = select(table).where(table.c.updated_at > window.lower)
    if window.upper is not None:
        query = query.where(table.c.updated_at <= window.upper)
    if after is not None:
        query = query.where(tuple_(table.c.updated_at, key) > tuple_(after.updated_at, after.key))
    query = query.order_by(table.c.updated_at, key).limit(page_size)
    result = await connection.execute(query)
    return [dict(row) for row in result.mappings()]
