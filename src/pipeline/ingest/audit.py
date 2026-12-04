"""The nightly deletion audit: rows left for any deleted owner, which must be 0 (phase 3, N8).

It counts, independently of the code that deletes:
- in the warehouse: requests still owned by a deleted owner or naming a deleted user,
  steps and feedback whose request is gone, and fct_requests rows whose request is gone
  (the marts are rebuilt every hour, so a leftover there means a build is failing);
- in the lake's closed days: the same requests, and steps or feedback whose request
  appears in no lake file. Today's folder is rewritten tonight, inside the 1-day budget.
"""

from datetime import date
from pathlib import Path

import duckdb

from ava.metadata.tables import feedback, requests, steps
from pipeline.ingest.compaction import DELETED_USERS, day_folders, load_deleted_requests

OWNED_BY_DELETED = f"""(
    EXISTS (SELECT 1 FROM raw_deletions d WHERE
        (d.owner_kind = 'user' AND r.user_id = d.owner_id AND r.business_id IS NULL)
        OR (d.owner_kind = 'business' AND r.business_id = d.owner_id))
    OR r.user_id IN ({DELETED_USERS}))"""
MART_TABLE = "fct_requests"


def _count(warehouse: duckdb.DuckDBPyConnection, sql: str, parameters: list[object]) -> int:
    row = warehouse.execute(sql, parameters).fetchone()
    return int(row[0]) if row else 0


def _closed_files(lake_dir: Path, table_name: str, today: date) -> list[str]:
    folders = day_folders(lake_dir, table_name, before=today)
    return [str(path) for folder in folders for path in sorted(folder.glob("*.parquet"))]


def _warehouse_leftovers(warehouse: duckdb.DuckDBPyConnection) -> dict[str, int]:
    counts = {
        "warehouse raw_requests": _count(
            warehouse, f"SELECT count(*) FROM raw_requests r WHERE {OWNED_BY_DELETED}", []
        )
    }
    for child in ("raw_steps", "raw_feedback"):
        counts[f"warehouse {child}"] = _count(
            warehouse,
            f"SELECT count(*) FROM {child} WHERE request_id NOT IN "
            "(SELECT request_id FROM raw_requests)",
            [],
        )
    tables = {row[0] for row in warehouse.execute("SHOW TABLES").fetchall()}
    if MART_TABLE in tables:
        counts[f"warehouse {MART_TABLE}"] = _count(
            warehouse,
            f"SELECT count(*) FROM {MART_TABLE} WHERE request_id::VARCHAR NOT IN "
            "(SELECT request_id FROM raw_requests)",
            [],
        )
    return counts


def _lake_leftovers(
    warehouse: duckdb.DuckDBPyConnection, lake_dir: Path, today: date
) -> dict[str, int]:
    counts: dict[str, int] = {}
    request_files = _closed_files(lake_dir, requests.name, today)
    if request_files:
        counts["lake requests"] = _count(
            warehouse,
            "SELECT count(*) FROM read_parquet(?, hive_partitioning = false, "
            f"union_by_name = true) r WHERE {OWNED_BY_DELETED}",
            [request_files],
        )
    load_deleted_requests(warehouse, lake_dir)  # the view lake_requests: every requests file
    for child in (steps, feedback):
        files = _closed_files(lake_dir, child.name, today)
        if files:
            counts[f"lake {child.name}"] = _count(
                warehouse,
                "SELECT count(*) FROM read_parquet(?, hive_partitioning = false, "
                "union_by_name = true) WHERE request_id NOT IN (SELECT request_id FROM "
                "lake_requests)",
                [files],
            )
    return counts


def count_leftovers(
    warehouse: duckdb.DuckDBPyConnection, lake_dir: Path, today: date
) -> dict[str, int]:
    """Rows left for deleted owners, by place; every count must be 0."""
    return {**_warehouse_leftovers(warehouse), **_lake_leftovers(warehouse, lake_dir, today)}
