"""The warehouse side of the ingest: raw tables, the upsert, deletions, the bookmark.

Raw tables are exact copies of Ava's metadata (dbt's raw layer reads them).
Every function here runs inside the caller's transaction, so a page's upsert,
its deletions and the bookmark move commit together or not at all
(phase 4, section 3, steps 4-6).
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import duckdb
from sqlalchemy import Table

from ava.metadata.tables import feedback, requests, steps
from pipeline.ingest.sources import INGEST_ORDER, key_column, raw_table_ddl, raw_table_name

# UTC, like dbt's profile (transform/profiles.yml): otherwise DuckDB uses the
# machine's time zone, and days and hours shift between a laptop and CI.
WAREHOUSE_CONFIG: dict[str, str | bool | int | float | list[str]] = {"TimeZone": "UTC"}

# Before any data: the first run reads everything.
EARLIEST_BOOKMARK = datetime(1970, 1, 1, tzinfo=UTC)

STATE_DDL = (
    """CREATE TABLE IF NOT EXISTS ingest_state (
        table_name VARCHAR PRIMARY KEY, bookmark TIMESTAMPTZ NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS ingest_runs (
        run_id VARCHAR, table_name VARCHAR, mode VARCHAR, started_at TIMESTAMPTZ,
        finished_at TIMESTAMPTZ, rows_read BIGINT, rows_inserted BIGINT,
        rows_updated BIGINT, rows_deleted BIGINT)""",
)

# The requests a deletion row removes: a person's personal ones, or all of a business's.
OWNED_REQUESTS = """
    SELECT r.request_id FROM raw_requests r JOIN incoming d
      ON (d.owner_kind = 'user' AND r.user_id = d.owner_id AND r.business_id IS NULL)
      OR (d.owner_kind = 'business' AND r.business_id = d.owner_id)
"""


@dataclass(frozen=True)
class PageCounts:
    inserted: int
    updated: int


@dataclass(frozen=True)
class RunLog:
    run_id: str
    table_name: str
    mode: str
    started_at: datetime
    finished_at: datetime
    rows_read: int
    rows_inserted: int
    rows_updated: int
    rows_deleted: int


def open_warehouse(path: Path) -> duckdb.DuckDBPyConnection:
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = duckdb.connect(str(path), config=WAREHOUSE_CONFIG)
    for table in INGEST_ORDER:
        connection.execute(raw_table_ddl(table))
    for statement in STATE_DDL:
        connection.execute(statement)
    return connection


def _changed_rows(connection: duckdb.DuckDBPyConnection, sql: str) -> int:
    """Runs a DELETE, INSERT or UPDATE and returns how many rows it changed."""
    result = connection.execute(sql).fetchone()
    return int(result[0]) if result else 0


def upsert_page(connection: duckdb.DuckDBPyConnection, table: Table, lake_file: Path) -> PageCounts:
    """Loads one lake file. A copy replaces the stored row only if it is newer,
    because the lookback re-reads rows the warehouse may already have in a later state."""
    connection.execute(
        # The lake's date=... folders would otherwise become an extra column.
        "CREATE OR REPLACE TEMP TABLE incoming AS "
        "SELECT * FROM read_parquet(?, hive_partitioning = false)",
        [str(lake_file)],
    )
    raw, key = raw_table_name(table), key_column(table).name
    updated = _changed_rows(
        connection,
        f"DELETE FROM {raw} WHERE {key} IN ("
        f"SELECT i.{key} FROM incoming i JOIN {raw} r USING ({key}) "
        f"WHERE i.updated_at > r.updated_at)",
    )
    written = _changed_rows(
        connection,
        f"INSERT INTO {raw} BY NAME SELECT * FROM incoming i "
        f"WHERE NOT EXISTS (SELECT 1 FROM {raw} r WHERE r.{key} = i.{key})",
    )
    return PageCounts(inserted=written - updated, updated=updated)


def apply_deletions(connection: duckdb.DuckDBPyConnection) -> int:
    """Applies the deletion rows just loaded into `incoming` to the raw tables (A8, N8).

    Mirrors Ava's own rule: a person's personal requests go, with their steps
    and feedback; business requests they made stay, with their id removed.
    """
    removed = 0
    for child in (steps, feedback):
        removed += _changed_rows(
            connection,
            f"DELETE FROM {raw_table_name(child)} WHERE request_id IN ({OWNED_REQUESTS})",
        )
    removed += _changed_rows(
        connection, f"DELETE FROM {raw_table_name(requests)} WHERE request_id IN ({OWNED_REQUESTS})"
    )
    connection.execute(
        "UPDATE raw_requests SET user_id = NULL "
        "WHERE user_id IN (SELECT owner_id FROM incoming WHERE owner_kind = 'user')"
    )
    return removed


def read_bookmark(connection: duckdb.DuckDBPyConnection, table: Table) -> datetime:
    row = connection.execute(
        "SELECT bookmark FROM ingest_state WHERE table_name = ?", [table.name]
    ).fetchone()
    return row[0] if row else EARLIEST_BOOKMARK


def save_bookmark(connection: duckdb.DuckDBPyConnection, table: Table, bookmark: datetime) -> None:
    connection.execute(
        "INSERT INTO ingest_state VALUES (?, ?) "
        "ON CONFLICT (table_name) DO UPDATE SET bookmark = excluded.bookmark",
        [table.name, bookmark],
    )


def log_run(connection: duckdb.DuckDBPyConnection, run: RunLog) -> None:
    connection.execute(
        "INSERT INTO ingest_runs VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [
            run.run_id,
            run.table_name,
            run.mode,
            run.started_at,
            run.finished_at,
            run.rows_read,
            run.rows_inserted,
            run.rows_updated,
            run.rows_deleted,
        ],
    )
