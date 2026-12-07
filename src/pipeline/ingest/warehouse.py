"""The warehouse side of the ingest that stays ours (D45): the raw tables and deletions.

dlt merges each metadata table into its raw table (run.py), but it makes a table only
once rows arrive, and dbt and the deletions need all four from the start, so they are
created here from Yosan's own table definitions. Deletions follow Yosan's rule, which no
merge strategy expresses: a person's personal requests go, with their steps and
feedback; business requests they made stay, with their id removed.
"""

from datetime import UTC, datetime
from pathlib import Path

import duckdb

from ava.metadata.tables import feedback, requests, steps
from pipeline.ingest.sources import INGEST_ORDER, raw_table_ddl, raw_table_name

# UTC, like dbt's profile (transform/profiles.yml): otherwise DuckDB uses the
# machine's time zone, and days and hours shift between a laptop and CI.
WAREHOUSE_CONFIG: dict[str, str | bool | int | float | list[str]] = {"TimeZone": "UTC"}

# Before any data: the first run reads everything.
EARLIEST_BOOKMARK = datetime(1970, 1, 1, tzinfo=UTC)

# The requests a deletion row removes: a person's personal ones, or all of a business's.
OWNED_REQUESTS = """
    SELECT r.request_id FROM raw_requests r JOIN raw_deletions d
      ON (d.owner_kind = 'user' AND r.user_id = d.owner_id AND r.business_id IS NULL)
      OR (d.owner_kind = 'business' AND r.business_id = d.owner_id)
"""


def create_raw_tables(connection: duckdb.DuckDBPyConnection) -> None:
    for table in INGEST_ORDER:
        connection.execute(raw_table_ddl(table))


def open_warehouse(path: Path) -> duckdb.DuckDBPyConnection:
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = duckdb.connect(str(path), config=WAREHOUSE_CONFIG)
    create_raw_tables(connection)
    return connection


def _changed_rows(connection: duckdb.DuckDBPyConnection, sql: str) -> int:
    """Runs a DELETE or UPDATE and returns how many rows it changed."""
    result = connection.execute(sql).fetchone()
    return int(result[0]) if result else 0


def apply_all_deletions(connection: duckdb.DuckDBPyConnection) -> int:
    """Applies every deletion row to the raw tables (A8, N8); returns the rows removed.

    All of them, every run: the table is short, a second pass changes nothing, and a
    deletion lands even if a run stopped between its load and this step.
    """
    connection.begin()
    try:
        removed = 0
        for child in (steps, feedback):
            removed += _changed_rows(
                connection,
                f"DELETE FROM {raw_table_name(child)} WHERE request_id IN ({OWNED_REQUESTS})",
            )
        removed += _changed_rows(
            connection,
            f"DELETE FROM {raw_table_name(requests)} WHERE request_id IN ({OWNED_REQUESTS})",
        )
        connection.execute(
            "UPDATE raw_requests SET user_id = NULL WHERE user_id IN "
            "(SELECT owner_id FROM raw_deletions WHERE owner_kind = 'user')"
        )
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    return removed
