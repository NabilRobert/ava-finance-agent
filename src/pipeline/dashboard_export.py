"""The dashboard's copy of the marts, in a file Evidence can read (D12).

Evidence's DuckDB plugin is built on DuckDB 1.4, which can't open a file in
DuckDB 2.0's own storage format (the warehouse's). So after each build the 9
marts, and nothing else (no raw rows, no facts), are copied into a small file
written in the v1.0.0 storage format, which both versions read. Only aggregates
leave the warehouse this way.
"""

from pathlib import Path

import duckdb

DASHBOARD_TABLES = (
    "mart_accuracy",
    "mart_cache",
    "mart_cost",
    "mart_failure_labels",
    "mart_failure_rate",
    "mart_latency",
    "mart_price_freshness",
    "mart_refusals",
    "mart_retries",
)
# The oldest format DuckDB 2.0 can write; DuckDB 1.x reads it.
DASHBOARD_STORAGE_VERSION = "v1.0.0"


def export_dashboard(warehouse_path: Path, dashboard_path: Path) -> int:
    """Copies the marts into `dashboard_path`; returns how many tables were copied.

    Written to a temporary file and renamed, so the dashboard never reads half a file.
    """
    partial = dashboard_path.with_suffix(".partial")
    partial.unlink(missing_ok=True)
    dashboard_path.parent.mkdir(parents=True, exist_ok=True)
    with duckdb.connect() as session:
        session.execute("ATTACH ? AS warehouse (READ_ONLY)", [str(warehouse_path)])
        session.execute(
            "ATTACH ? AS dashboard (STORAGE_VERSION ?)", [str(partial), DASHBOARD_STORAGE_VERSION]
        )
        for table in DASHBOARD_TABLES:
            # Table names come from the fixed list above, never from input.
            copy = f"CREATE TABLE dashboard.{table} AS SELECT * FROM warehouse.main.{table}"  # noqa: S608
            session.execute(copy)
        session.execute("DETACH dashboard")
    partial.replace(dashboard_path)
    return len(DASHBOARD_TABLES)
