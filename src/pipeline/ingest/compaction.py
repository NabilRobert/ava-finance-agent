"""The nightly lake rewrite (phase 4, section 3): compaction and the deletion rewrite.

Each closed day's folder of a table (`<table>/date=<day>/`, one file per ingest page)
becomes one file holding the newest copy of each row, without the rows of owners
deleted since. Deletion reaches the lake within a day this way (N8). Today's folder is
left alone: the hourly runs are still writing it.

What a deletion removes mirrors the ingest's rule (warehouse.py: apply_all_deletions): a
person's personal requests go, with their steps and feedback; business requests they
made stay, with their id removed. The new file is written before the old ones are
removed, so a crash in between leaves duplicates, which readers of the lake already
handle by keeping the newest copy of each key.
"""

from dataclasses import dataclass
from datetime import date
from pathlib import Path

import duckdb

from ava.ids import uuid7
from ava.metadata.tables import requests
from pipeline.ingest.sources import INGEST_ORDER, OWNERLESS_TABLES, key_column

COMPACTED_PREFIX = "compacted-"
DAY_FOLDER_PREFIX = "date="
# The requests a deletion removes, found in the lake itself: the warehouse has already
# deleted them. `lake_requests` is every requests file; `raw_deletions` is the warehouse's.
DELETED_REQUESTS = """
    CREATE OR REPLACE TEMP TABLE deleted_requests AS
    SELECT DISTINCT r.request_id FROM lake_requests r JOIN raw_deletions d
      ON (d.owner_kind = 'user' AND r.user_id = d.owner_id AND r.business_id IS NULL)
      OR (d.owner_kind = 'business' AND r.business_id = d.owner_id)
"""
DELETED_REQUEST_IDS = "SELECT request_id FROM deleted_requests"
DELETED_USERS = "SELECT owner_id FROM raw_deletions WHERE owner_kind = 'user'"
# Before the first requests file exists: an empty table with the columns the queries use.
NO_REQUESTS = (
    "(SELECT NULL::VARCHAR AS request_id, NULL::VARCHAR AS user_id, "
    "NULL::VARCHAR AS business_id WHERE false)"
)
KEYS = {table.name: key_column(table).name for table in INGEST_ORDER}


@dataclass(frozen=True)
class RewriteSummary:
    folders_rewritten: int
    files_removed: int


def day_folders(lake_dir: Path, table_name: str, before: date) -> list[Path]:
    """The table's day folders for days before `before`, oldest first."""
    table_dir = lake_dir / table_name
    if not table_dir.exists():
        return []
    folders = [
        folder
        for folder in table_dir.iterdir()
        if folder.is_dir()
        and folder.name.startswith(DAY_FOLDER_PREFIX)
        and date.fromisoformat(folder.name.removeprefix(DAY_FOLDER_PREFIX)) < before
    ]
    return sorted(folders)


def read_lake_sql(pattern: str) -> str:
    """Every lake file matching the glob; the date= folders must not become a column."""
    return f"read_parquet('{pattern}', hive_partitioning = false, union_by_name = true)"


def load_deleted_requests(warehouse: duckdb.DuckDBPyConnection, lake_dir: Path) -> None:
    """Fills the temp table `deleted_requests` from the lake's requests files."""
    requests_dir = lake_dir / requests.name
    if any(requests_dir.glob(f"{DAY_FOLDER_PREFIX}*/*.parquet")):
        source = read_lake_sql(str(requests_dir / f"{DAY_FOLDER_PREFIX}*" / "*.parquet"))
    else:
        source = NO_REQUESTS
    warehouse.execute(f"CREATE OR REPLACE TEMP VIEW lake_requests AS SELECT * FROM {source}")
    warehouse.execute(DELETED_REQUESTS)


def affected_condition(table_name: str) -> str | None:
    """Which of a table's rows a deletion touches; None for a table with no owner."""
    if table_name in OWNERLESS_TABLES:
        return None
    condition = f"request_id IN ({DELETED_REQUEST_IDS})"
    if table_name == requests.name:
        condition += f" OR user_id IN ({DELETED_USERS})"
    return condition


def _kept_rows_sql(table_name: str, folder: Path) -> str:
    """The folder's newest copy of each row, without deleted owners' rows."""
    key = KEYS[table_name]
    newest = (
        f"SELECT * FROM {read_lake_sql(str(folder / '*.parquet'))} "
        f"QUALIFY row_number() OVER (PARTITION BY {key} ORDER BY updated_at DESC) = 1"
    )
    if table_name in OWNERLESS_TABLES:
        return newest
    kept = f"SELECT * FROM ({newest}) WHERE request_id NOT IN ({DELETED_REQUEST_IDS})"
    if table_name != requests.name:
        return kept
    blank_user = f"CASE WHEN user_id IN ({DELETED_USERS}) THEN NULL ELSE user_id END AS user_id"
    return f"SELECT * REPLACE ({blank_user}) FROM ({kept})"


def _needs_rewrite(
    warehouse: duckdb.DuckDBPyConnection, table_name: str, folder: Path, files: list[Path]
) -> bool:
    """More than one file, a file not yet compacted, or a row a deletion touches."""
    if len(files) > 1 or not files[0].name.startswith(COMPACTED_PREFIX):
        return True
    condition = affected_condition(table_name)
    if condition is None:
        return False
    source = read_lake_sql(str(folder / "*.parquet"))
    row = warehouse.execute(f"SELECT count(*) FROM {source} WHERE {condition}").fetchone()
    return row is not None and row[0] > 0


def rewrite_folder(warehouse: duckdb.DuckDBPyConnection, table_name: str, folder: Path) -> int:
    """Rewrites one day folder as one file; returns how many files it replaced (0 if none)."""
    files = sorted(folder.glob("*.parquet"))
    if not files or not _needs_rewrite(warehouse, table_name, folder, files):
        return 0
    target = folder / f"{COMPACTED_PREFIX}{uuid7()}.parquet"
    kept = _kept_rows_sql(table_name, folder)
    warehouse.execute(f"COPY ({kept}) TO '{target}' (FORMAT parquet, COMPRESSION zstd)")
    for old in files:
        old.unlink()
    return len(files)


def rewrite_lake(
    warehouse: duckdb.DuckDBPyConnection, lake_dir: Path, today: date
) -> RewriteSummary:
    """Compacts every closed day of every table, dropping deleted owners' rows."""
    load_deleted_requests(warehouse, lake_dir)
    rewritten = removed = 0
    for table in INGEST_ORDER:
        for folder in day_folders(lake_dir, table.name, before=today):
            replaced = rewrite_folder(warehouse, table.name, folder)
            rewritten += 1 if replaced else 0
            removed += replaced
    return RewriteSummary(folders_rewritten=rewritten, files_removed=removed)
