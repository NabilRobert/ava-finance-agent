"""One ingest run: for each metadata table, page by page, source to lake to warehouse.

The loop (phase 4, section 3):
  1. read the table's bookmark
  2. fetch rows with updated_at after (bookmark - 15 minutes), in pages
  3. write the page to the lake
  4-6. upsert it, apply deletions, move the bookmark: one transaction
  7. log the run

A backfill is the same loop over a fixed window that leaves the bookmark alone (P2).
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import cast

import duckdb
from sqlalchemy import Table
from sqlalchemy.ext.asyncio import AsyncEngine

from ava.ids import uuid7
from ava.metadata.tables import deletions
from pipeline.ingest.extract import PAGE_SIZE, Position, Window, fetch_page
from pipeline.ingest.lake import lake_file_path, write_page
from pipeline.ingest.sources import INGEST_ORDER, key_column
from pipeline.ingest.warehouse import (
    RunLog,
    apply_deletions,
    log_run,
    read_bookmark,
    save_bookmark,
    upsert_page,
)

# Rows committed a moment late can carry an updated_at slightly older than the
# bookmark; every run re-reads this much, and the upsert makes that harmless.
LOOKBACK = timedelta(minutes=15)


@dataclass(frozen=True)
class IngestTarget:
    """Where a run reads from and writes to."""

    source: AsyncEngine
    warehouse: duckdb.DuckDBPyConnection
    lake_dir: Path
    page_size: int = PAGE_SIZE


@dataclass(frozen=True)
class _PageResult:
    inserted: int
    updated: int
    deleted: int


@dataclass
class _Tally:
    rows_read: int = 0
    inserted: int = 0
    updated: int = 0
    deleted: int = 0

    def add(self, rows_read: int, page: _PageResult) -> None:
        self.rows_read += rows_read
        self.inserted += page.inserted
        self.updated += page.updated
        self.deleted += page.deleted


def _position_of(row: dict[str, object], table: Table) -> Position:
    updated_at = cast(datetime, row["updated_at"])
    return Position(updated_at=updated_at, key=row[key_column(table).name])


def _load_page(
    target: IngestTarget, table: Table, lake_file: Path, new_bookmark: datetime | None
) -> _PageResult:
    """Steps 4-6 in one warehouse transaction: all of it lands, or none of it."""
    connection = target.warehouse
    connection.begin()
    try:
        counts = upsert_page(connection, table, lake_file)
        removed = apply_deletions(connection) if table is deletions else 0
        if new_bookmark is not None:
            save_bookmark(connection, table, new_bookmark)
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    return _PageResult(inserted=counts.inserted, updated=counts.updated, deleted=removed)


async def _fetch(
    target: IngestTarget, table: Table, window: Window, after: Position | None
) -> list[dict[str, object]]:
    async with target.source.connect() as connection:
        return await fetch_page(connection, table, window, after, target.page_size)


async def _ingest_table(
    target: IngestTarget, table: Table, window: Window, run_id: str, moves_bookmark: bool
) -> RunLog:
    started_at = datetime.now(UTC)
    tally = _Tally()
    bookmark = read_bookmark(target.warehouse, table)
    after: Position | None = None
    page = 0
    while rows := await _fetch(target, table, window, after):
        after = _position_of(rows[-1], table)
        bookmark = max(bookmark, after.updated_at)
        lake_file = lake_file_path(target.lake_dir, table, started_at, run_id, page)
        write_page(lake_file, table, rows)
        tally.add(
            len(rows), _load_page(target, table, lake_file, bookmark if moves_bookmark else None)
        )
        page += 1
        if len(rows) < target.page_size:
            break
    return RunLog(
        run_id=run_id,
        table_name=table.name,
        mode="incremental" if moves_bookmark else "backfill",
        started_at=started_at,
        finished_at=datetime.now(UTC),
        rows_read=tally.rows_read,
        rows_inserted=tally.inserted,
        rows_updated=tally.updated,
        rows_deleted=tally.deleted,
    )


async def ingest(target: IngestTarget) -> list[RunLog]:
    """The hourly run: every table from its bookmark, minus the lookback."""
    run_id = str(uuid7())
    logs: list[RunLog] = []
    for table in INGEST_ORDER:
        window = Window(lower=read_bookmark(target.warehouse, table) - LOOKBACK)
        logs.append(await _ingest_table(target, table, window, run_id, moves_bookmark=True))
    for run_log in logs:
        log_run(target.warehouse, run_log)
    return logs


async def backfill(target: IngestTarget, since: datetime, until: datetime) -> list[RunLog]:
    """Re-reads a fixed range; re-filling a loaded range changes nothing (P2)."""
    run_id = str(uuid7())
    logs: list[RunLog] = []
    for table in INGEST_ORDER:
        logs.append(
            await _ingest_table(target, table, Window(since, until), run_id, moves_bookmark=False)
        )
    for run_log in logs:
        log_run(target.warehouse, run_log)
    return logs
