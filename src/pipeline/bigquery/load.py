"""Copies the warehouse's raw tables into BigQuery with load jobs (D29).

The sandbox refuses INSERT, UPDATE, DELETE and MERGE, so each raw table is
written as a Parquet file and loaded whole, replacing the table. Load jobs
are free. The source is the warehouse, not the lake: the warehouse has one
copy of each row and no rows of deleted owners, while the lake keeps both
until the nightly rewrite. A deletion reaches BigQuery at the next load.
"""

from pathlib import Path

import duckdb
from google.cloud import bigquery

from pipeline.ingest.sources import INGEST_ORDER, raw_table_name


def export_raw_tables(warehouse: duckdb.DuckDBPyConnection, folder: Path) -> list[Path]:
    """One Parquet file per raw table; ids are already text, times are UTC."""
    paths: list[Path] = []
    for table in INGEST_ORDER:
        name = raw_table_name(table)
        path = folder / f"{name}.parquet"
        quoted_path = str(path).replace("'", "''")
        warehouse.execute(f"COPY {name} TO '{quoted_path}' (FORMAT parquet)")
        paths.append(path)
    return paths


def load_file(client: bigquery.Client, table_id: str, path: Path) -> int:
    """Replaces the table with the file's rows; returns how many were loaded."""
    config = bigquery.LoadJobConfig(
        source_format=bigquery.SourceFormat.PARQUET,
        write_disposition=bigquery.WriteDisposition.WRITE_TRUNCATE,
    )
    with path.open("rb") as file:
        job = client.load_table_from_file(file, table_id, job_config=config)
    job.result()
    return job.output_rows or 0


def load_raw_tables(
    warehouse: duckdb.DuckDBPyConnection, client: bigquery.Client, raw_dataset: str, folder: Path
) -> dict[str, int]:
    """Every raw table, exported and loaded; returns the rows loaded per table."""
    loaded: dict[str, int] = {}
    for path in export_raw_tables(warehouse, folder):
        table_id = f"{client.project}.{raw_dataset}.{path.stem}"
        loaded[path.stem] = load_file(client, table_id, path)
    return loaded
