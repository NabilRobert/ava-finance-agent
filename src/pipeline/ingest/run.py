"""One ingest run, on dlt (D45): the metadata tables into the lake, then the warehouse,
then the deletions.

  1. lake: each table after its cursor (updated_at) minus the 15-minute lookback, read
     from Postgres through the read-only login (N4), written as Parquet files per table
     and day (dlt's filesystem destination);
  2. warehouse: the lake's new files, read back as Arrow batches, merged into DuckDB's
     raw tables on each table's key, the newest updated_at first. Only files dlt wrote
     (named after their numeric load id): the nightly compaction's rewritten files hold
     older copies of rows, which must never be read back over newer ones;
  3. deletions (ours, not dlt's): every deletion row is applied again, as Yosan's rule
     says (a person's personal requests go, business ones stay with the id cleared).

dlt keeps each pipeline's cursor in its own state, saved with the load it belongs to,
so a cursor moves only when its load lands. A backfill reads a fixed window and leaves
the cursors alone (P2). dlt reads each table in one ordered, streamed query, so rows
sharing one updated_at are never skipped or read twice.
"""

import asyncio
import os
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

import duckdb
from sqlalchemy.ext.asyncio import AsyncEngine

# dlt reports anonymous usage to its makers unless told not to; nothing leaves this box.
os.environ.setdefault("RUNTIME__DLTHUB_TELEMETRY", "false")

import dlt
from dlt.common.data_types.typing import TDataType
from dlt.common.schema.typing import TSchemaContract, TTableSchemaColumns
from dlt.extract import DltResource
from dlt.extract.incremental import Incremental
from dlt.sources.filesystem import filesystem, read_parquet
from dlt.sources.sql_database import sql_table
from sqlalchemy import Table

from pipeline.ingest.sources import INGEST_ORDER, key_column, raw_column_type, raw_table_name
from pipeline.ingest.warehouse import (
    EARLIEST_BOOKMARK,
    apply_all_deletions,
    create_raw_tables,
)
from pipeline.tracing import traced

LOOKBACK = timedelta(minutes=15)
PAGE_SIZE = 5000  # rows dlt reads and writes at a time
INCREMENTAL = "ingest"
BACKFILL = "backfill"
LAKE_LAYOUT = "{table_name}/date={YYYY}-{MM}-{DD}/{load_id}.{file_id}.{ext}"
DLT_LAKE_MARKER = "init"  # the file dlt writes when it creates a filesystem dataset
# dlt's files start with their load id, a number; the compaction's start with "compacted-".
DLT_FILES = "**/[0-9]*.parquet"
# dlt's names for the raw tables' column types (sources.py).
DLT_TYPES: dict[str, TDataType] = {
    "VARCHAR": "text",
    "BOOLEAN": "bool",
    "BIGINT": "bigint",
    "TIMESTAMPTZ": "timestamp",
}
# A new column in Yosan's tables is refused, not loaded silently (the schema check).
FROZEN_COLUMNS: TSchemaContract = {"tables": "evolve", "columns": "freeze", "data_type": "freeze"}


@dataclass(frozen=True)
class IngestTarget:
    """Where a run reads from and writes to."""

    source: AsyncEngine  # the read-only login
    warehouse: duckdb.DuckDBPyConnection
    lake_dir: Path
    page_size: int = PAGE_SIZE

    @property
    def state_dir(self) -> Path:
        """dlt's working folder (cursors, load packages), beside the lake."""
        return self.lake_dir.parent / "dlt"


@dataclass(frozen=True)
class RunLog:
    run_id: str
    table_name: str
    mode: str
    started_at: datetime
    finished_at: datetime
    rows_read: int
    rows_deleted: int


@dataclass(frozen=True)
class _Window:
    since: datetime | None = None
    until: datetime | None = None


def _sync_url(source: AsyncEngine) -> str:
    """dlt's SQL source is synchronous: the same login through psycopg, not asyncpg."""
    url = source.url.render_as_string(hide_password=False)
    return url.replace("postgresql+asyncpg://", "postgresql+psycopg://", 1)


def _cursor(window: _Window) -> Incremental[datetime]:
    return dlt.sources.incremental(
        "updated_at",
        initial_value=window.since or EARLIEST_BOOKMARK,
        end_value=window.until,
        lag=LOOKBACK.total_seconds() if window.until is None else None,
        range_start="open",
        range_end="closed",
    )


@dlt.source(name="ava", max_table_nesting=0, schema_contract=FROZEN_COLUMNS)
def metadata_tables(credentials: str, window: _Window, page_size: int) -> Iterator[DltResource]:
    """Each metadata table after its cursor, for the lake."""
    for table in INGEST_ORDER:
        yield sql_table(
            credentials=credentials,
            table=table.name,
            incremental=_cursor(window),
            primary_key=key_column(table).name,
            backend="pyarrow",
            chunk_size=page_size,
            # Read the table's layout at run time, not when the source is built.
            defer_table_reflect=True,
        ).with_name(table.name)


def _column_hints(table: Table) -> TTableSchemaColumns:
    """Every column's type, from Yosan's table definition: Parquet carries no type for a
    column that is all null in a file, and dlt then never creates it (business_id,
    before any business), which dbt's staging needs."""
    hints: TTableSchemaColumns = {
        column.name: {"data_type": DLT_TYPES[raw_column_type(column)], "nullable": True}
        for column in table.columns
    }
    hints["updated_at"]["dedup_sort"] = "desc"
    return hints


def lake_files(lake_dir: Path) -> list[DltResource]:
    """Each table's new lake files, as rows for the warehouse. Arrow batches straight
    through: as Python dicts a week took 21 s and 2 GB (the spike, D45)."""
    resources: list[DltResource] = []
    for table in INGEST_ORDER:
        files = filesystem(
            bucket_url=(lake_dir / table.name).as_uri(),
            file_glob=DLT_FILES,
            incremental=dlt.sources.incremental("modification_date"),
        )
        rows = (files | read_parquet(use_pyarrow=True)).with_name(raw_table_name(table))
        rows.apply_hints(
            primary_key=key_column(table).name,
            write_disposition={"disposition": "merge", "strategy": "delete-insert"},
            columns=_column_hints(table),
        )
        resources.append(rows)
    return resources


def _row_counts(pipeline: dlt.Pipeline) -> dict[str, int]:
    trace = pipeline.last_trace
    assert trace is not None  # the run just before set it; dlt allows None for a pipeline never run
    info = trace.last_normalize_info
    return dict(info.row_counts) if info is not None else {}


class OldLakeError(RuntimeError):
    """The lake folder holds files dlt didn't write: the hand-built ingest's lake."""


def _ready_lake(lake_dir: Path) -> None:
    """dlt creates the lake folder itself and refuses one it didn't make, with a bare
    FileExistsError deep in its load step. An empty folder (a fresh volume) is removed so dlt
    can make it; one holding files without dlt's marker is the lake from before D45, which
    dlt must not mix with its own, so the run stops and says what to do."""
    if not lake_dir.is_dir() or (lake_dir / DLT_LAKE_MARKER).exists():
        return
    if not any(lake_dir.iterdir()):
        lake_dir.rmdir()
        return
    raise OldLakeError(
        f"{lake_dir} holds a lake from before the ingest moved to dlt (D45). Move it aside "
        f"(for example to {lake_dir.name}.old), then run `ava-pipeline backfill` to rebuild it "
        "from Yosan's database."
    )


def _load(target: IngestTarget, window: _Window) -> tuple[str, dict[str, int], int]:
    """Lake, warehouse, deletions; returns the lake's load id, rows read and rows deleted."""
    credentials = _sync_url(target.source)
    _ready_lake(target.lake_dir)
    lake = dlt.pipeline(
        pipeline_name="ava_lake",
        destination=dlt.destinations.filesystem(
            bucket_url=target.lake_dir.parent.as_uri(), layout=LAKE_LAYOUT
        ),
        dataset_name=target.lake_dir.name,
        pipelines_dir=str(target.state_dir),
    )
    with traced("load lake"):
        lake_info = lake.run(
            metadata_tables(credentials, window, target.page_size),
            loader_file_format="parquet",
        )
    warehouse = dlt.pipeline(
        pipeline_name="ava_warehouse",
        destination=dlt.destinations.duckdb(target.warehouse),
        dataset_name="main",
        pipelines_dir=str(target.state_dir),
    )
    with traced("load warehouse"):
        warehouse.run(lake_files(target.lake_dir))
    with traced("apply deletions") as span:
        deleted = apply_all_deletions(target.warehouse)
        span.set_attribute("ava_pipeline.rows_deleted", deleted)
    run_id = lake_info.loads_ids[0] if lake_info.loads_ids else "nothing-new"
    return run_id, _row_counts(lake), deleted


def _run(target: IngestTarget, mode: str, window: _Window) -> list[RunLog]:
    started_at = datetime.now(UTC)
    create_raw_tables(target.warehouse)  # dlt makes a table only once rows arrive
    with traced(mode) as span:
        run_id, rows_read, deleted = _load(target, window)
        span.set_attribute("ava_pipeline.run_id", run_id)
        for table in INGEST_ORDER:
            span.set_attribute(f"ava_pipeline.rows_read.{table.name}", rows_read.get(table.name, 0))
    finished_at = datetime.now(UTC)
    return [
        RunLog(
            run_id=run_id,
            table_name=table.name,
            mode=mode,
            started_at=started_at,
            finished_at=finished_at,
            rows_read=rows_read.get(table.name, 0),
            rows_deleted=deleted if table.name == "deletions" else 0,
        )
        for table in INGEST_ORDER
    ]


async def ingest(target: IngestTarget) -> list[RunLog]:
    """The hourly run: every table from its cursor, minus the lookback."""
    return await asyncio.to_thread(_run, target, INCREMENTAL, _Window())


async def backfill(target: IngestTarget, since: datetime, until: datetime) -> list[RunLog]:
    """Re-reads a fixed range; re-filling a loaded range changes nothing (P2)."""
    return await asyncio.to_thread(_run, target, BACKFILL, _Window(since, until))
