"""One ingest run: for each metadata table, page by page, source to lake to warehouse.

The loop (phase 4, section 3):
  1. read the table's bookmark
  2. fetch rows with updated_at after (bookmark - 15 minutes), in pages
  3. write the page to the lake
  4-6. upsert it, apply deletions, move the bookmark: one transaction
  7. log the run

A backfill is the same loop over a fixed window that leaves the bookmark alone (P2).
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import cast

import duckdb
from opentelemetry.trace import SpanKind
from opentelemetry.util.types import AttributeValue
from sqlalchemy import Table
from sqlalchemy.ext.asyncio import AsyncEngine

from ava.ids import uuid7
from ava.metadata.tables import deletions
from pipeline.ingest.extract import PAGE_SIZE, Position, Window, fetch_page
from pipeline.ingest.lake import lake_file_path, write_page
from pipeline.ingest.sources import INGEST_ORDER, key_column, raw_table_name
from pipeline.ingest.warehouse import (
    RunLog,
    apply_deletions,
    log_run,
    read_bookmark,
    save_bookmark,
    upsert_page,
)
from pipeline.tracing import traced

# Rows committed a moment late can carry an updated_at slightly older than the
# bookmark; every run re-reads this much, and the upsert makes that harmless.
LOOKBACK = timedelta(minutes=15)
INCREMENTAL = "ingest"
BACKFILL = "backfill"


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

    def as_attributes(self) -> dict[str, AttributeValue]:
        return {
            "ava_pipeline.rows_inserted": self.inserted,
            "ava_pipeline.rows_updated": self.updated,
            "ava_pipeline.rows_deleted": self.deleted,
        }


@dataclass
class _Tally:
    rows_read: int = 0
    inserted: int = 0
    updated: int = 0
    deleted: int = 0

    def as_attributes(self) -> dict[str, AttributeValue]:
        return {
            "ava_pipeline.rows_read": self.rows_read,
            "ava_pipeline.rows_inserted": self.inserted,
            "ava_pipeline.rows_updated": self.updated,
            "ava_pipeline.rows_deleted": self.deleted,
        }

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
    database: dict[str, AttributeValue] = {
        "db.system.name": "duckdb",
        "db.collection.name": raw_table_name(table),
    }
    with traced("load_page", SpanKind.CLIENT, database) as span:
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
        result = _PageResult(inserted=counts.inserted, updated=counts.updated, deleted=removed)
        span.set_attributes(result.as_attributes())
    return result


async def _fetch(
    target: IngestTarget, table: Table, window: Window, after: Position | None
) -> list[dict[str, object]]:
    database: dict[str, AttributeValue] = {
        "db.system.name": "postgresql",
        "db.operation.name": "SELECT",
        "db.collection.name": table.name,
    }
    with traced("fetch_page", SpanKind.CLIENT, database) as span:
        async with target.source.connect() as connection:
            rows = await fetch_page(connection, table, window, after, target.page_size)
        span.set_attribute("db.response.returned_rows", len(rows))
    return rows


@dataclass(frozen=True)
class _TableRun:
    table: Table
    window: Window
    run_id: str
    moves_bookmark: bool
    started_at: datetime


async def _copy_pages(target: IngestTarget, job: _TableRun) -> _Tally:
    """Steps 2-6 for one table, page by page."""
    tally = _Tally()
    bookmark = read_bookmark(target.warehouse, job.table)
    after: Position | None = None
    page = 0
    while rows := await _fetch(target, job.table, job.window, after):
        after = _position_of(rows[-1], job.table)
        bookmark = max(bookmark, after.updated_at)
        lake_file = lake_file_path(target.lake_dir, job.table, job.started_at, job.run_id, page)
        write_page(lake_file, job.table, rows)
        new_bookmark = bookmark if job.moves_bookmark else None
        tally.add(len(rows), _load_page(target, job.table, lake_file, new_bookmark))
        page += 1
        if len(rows) < target.page_size:
            break
    return tally


async def _ingest_table(target: IngestTarget, job: _TableRun) -> RunLog:
    with traced(
        f"ingest {job.table.name}", attributes={"ava_pipeline.table": job.table.name}
    ) as span:
        tally = await _copy_pages(target, job)
        span.set_attributes(tally.as_attributes())
    return RunLog(
        run_id=job.run_id,
        table_name=job.table.name,
        mode=INCREMENTAL if job.moves_bookmark else BACKFILL,
        started_at=job.started_at,
        finished_at=datetime.now(UTC),
        rows_read=tally.rows_read,
        rows_inserted=tally.inserted,
        rows_updated=tally.updated,
        rows_deleted=tally.deleted,
    )


async def _run(
    target: IngestTarget, mode: str, window_for: Callable[[Table], Window]
) -> list[RunLog]:
    run_id = str(uuid7())
    logs: list[RunLog] = []
    with traced(mode, attributes={"ava_pipeline.run_id": run_id}):
        for table in INGEST_ORDER:
            job = _TableRun(
                table, window_for(table), run_id, mode == INCREMENTAL, datetime.now(UTC)
            )
            logs.append(await _ingest_table(target, job))
    for run_log in logs:
        log_run(target.warehouse, run_log)
    return logs


async def ingest(target: IngestTarget) -> list[RunLog]:
    """The hourly run: every table from its bookmark, minus the lookback."""

    def from_bookmark(table: Table) -> Window:
        return Window(lower=read_bookmark(target.warehouse, table) - LOOKBACK)

    return await _run(target, INCREMENTAL, from_bookmark)


async def backfill(target: IngestTarget, since: datetime, until: datetime) -> list[RunLog]:
    """Re-reads a fixed range; re-filling a loaded range changes nothing (P2)."""
    return await _run(target, BACKFILL, lambda _table: Window(since, until))
