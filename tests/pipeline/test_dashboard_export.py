"""The dashboard's copy of the marts (D12): only the marts, in a format DuckDB 1.x reads."""

from pathlib import Path

import duckdb

from pipeline.dashboard_export import DASHBOARD_TABLES, export_dashboard

# DuckDB's storage version number for the v1.0.0 format; Evidence's DuckDB 1.4 reads it.
# DuckDB 2.0's own format is newer, and DuckDB 1.4 refuses to open it.
V1_STORAGE_NUMBER = 64
HEADER_VERSION_BYTES = slice(12, 20)  # after the 8-byte checksum and the "DUCK" magic


def _warehouse(path: Path) -> Path:
    with duckdb.connect(str(path)) as warehouse:
        for table in DASHBOARD_TABLES:
            warehouse.execute(f"CREATE TABLE {table} AS SELECT 1 AS requests")
        warehouse.execute("CREATE TABLE raw_requests AS SELECT 'secret-ish' AS user_id")
    return path


def test_the_dashboard_file_holds_the_marts_and_nothing_else(tmp_path: Path) -> None:
    dashboard = tmp_path / "out" / "dashboard.duckdb"
    copied = export_dashboard(_warehouse(tmp_path / "warehouse.duckdb"), dashboard)
    with duckdb.connect(str(dashboard), read_only=True) as copy:
        tables = {row[0] for row in copy.execute("SHOW TABLES").fetchall()}
    assert copied == len(DASHBOARD_TABLES)
    assert tables == set(DASHBOARD_TABLES)


def test_the_dashboard_file_is_in_the_format_duckdb_1_reads(tmp_path: Path) -> None:
    dashboard = tmp_path / "dashboard.duckdb"
    export_dashboard(_warehouse(tmp_path / "warehouse.duckdb"), dashboard)
    header = dashboard.read_bytes()[:20]
    assert header[8:12] == b"DUCK"
    assert int.from_bytes(header[HEADER_VERSION_BYTES], "little") == V1_STORAGE_NUMBER


def test_a_second_export_replaces_the_first(tmp_path: Path) -> None:
    warehouse, dashboard = _warehouse(tmp_path / "warehouse.duckdb"), tmp_path / "dashboard.duckdb"
    export_dashboard(warehouse, dashboard)
    export_dashboard(warehouse, dashboard)
    assert not dashboard.with_suffix(".partial").exists()
    with duckdb.connect(str(dashboard), read_only=True) as copy:
        assert copy.execute("SELECT count(*) FROM mart_cost").fetchone() == (1,)
