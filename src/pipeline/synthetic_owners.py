"""The owners the synthetic world made up, so data bound for BigQuery can be checked (D29).

Only synthetic data may leave the machine for BigQuery (Arthur, 2026-12-05).
`ava-pipeline generate` records every user and business id it creates in
`data/synthetic_owners.json`. Before a load, `require_only_synthetic` checks
that every row in the warehouse traces back to one of them. A real person's
id can never be on the list, so a warehouse holding any real row is refused
whole, not filtered.
"""

import json
from collections.abc import Iterable
from pathlib import Path
from uuid import UUID

import duckdb

# Every owner id a raw row names, directly or through its request. A step or
# rating whose request is missing has no known owner, so it counts as unknown.
UNKNOWN_OWNERS_SQL = """
WITH named AS (
    SELECT user_id AS owner_id FROM raw_requests WHERE user_id IS NOT NULL
    UNION ALL
    SELECT business_id FROM raw_requests WHERE business_id IS NOT NULL
    UNION ALL
    SELECT owner_id FROM raw_deletions
)
SELECT
    (SELECT count(DISTINCT owner_id) FROM named
        WHERE owner_id NOT IN (SELECT owner_id FROM synthetic_owners))
  + (SELECT count(*) FROM raw_steps
        WHERE request_id NOT IN (SELECT request_id FROM raw_requests))
  + (SELECT count(*) FROM raw_feedback
        WHERE request_id NOT IN (SELECT request_id FROM raw_requests))
"""


class NotSyntheticError(RuntimeError):
    pass


def record_owner_ids(path: Path, owner_ids: Iterable[UUID]) -> None:
    """Adds ids to the list; runs with other seeds add their own owners."""
    known = read_owner_ids(path) if path.exists() else frozenset[str]()
    merged = sorted(known | {str(owner_id) for owner_id in owner_ids})
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(merged, indent=0) + "\n")


def read_owner_ids(path: Path) -> frozenset[str]:
    loaded: list[str] = json.loads(path.read_text())
    return frozenset(loaded)


def count_unknown_owners(warehouse: duckdb.DuckDBPyConnection, owner_ids: frozenset[str]) -> int:
    """Owners, and orphaned steps or ratings, that the synthetic world didn't make."""
    warehouse.execute("CREATE OR REPLACE TEMP TABLE synthetic_owners (owner_id VARCHAR)")
    warehouse.execute(
        "INSERT INTO synthetic_owners SELECT unnest(?::VARCHAR[])", [sorted(owner_ids)]
    )
    row = warehouse.execute(UNKNOWN_OWNERS_SQL).fetchone()
    return int(row[0]) if row else 0


def require_only_synthetic(warehouse: duckdb.DuckDBPyConnection, owners_path: Path) -> None:
    if not owners_path.exists():
        raise NotSyntheticError(
            f"{owners_path} is missing, so nothing proves this warehouse is synthetic: "
            "run `ava-pipeline generate`, then ingest, then try again"
        )
    # The message gives no count: how many unknown owners there are could
    # describe real people, and those are never counted outside Ava.
    if count_unknown_owners(warehouse, read_owner_ids(owners_path)):
        raise NotSyntheticError(
            "the warehouse holds owners or rows the synthetic world didn't make, so it may "
            "hold real people's metadata: only synthetic data goes to BigQuery (D29)"
        )
