"""Writes each page as a Parquet file in the lake before the warehouse loads it.

The lake is the pipeline's copy of record (phase 4, "Lake files first"): the
warehouse can be rebuilt from it at any time. Files are grouped by table and
ingest date; the nightly compaction (slice 4) merges a day's files into one.
A crash after a file is written but before the warehouse commits leaves an
extra file whose rows the next run writes again, so readers of the lake keep
the newest copy of each key.
"""

from datetime import datetime
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
from sqlalchemy import Table

from pipeline.ingest.sources import arrow_schema, lake_value


def lake_file_path(
    lake_dir: Path, table: Table, run_started_at: datetime, run_id: str, page: int
) -> Path:
    folder = lake_dir / table.name / f"date={run_started_at.date().isoformat()}"
    return folder / f"{run_id}-{page:04d}.parquet"


def write_page(path: Path, table: Table, rows: list[dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    columns = {
        column.name: [lake_value(row[column.name]) for row in rows] for column in table.columns
    }
    # pyarrow-stubs leave some parameters of these two untyped; the schema checks the values.
    page = pa.Table.from_pydict(columns, schema=arrow_schema(table))  # pyright: ignore[reportUnknownMemberType]
    pq.write_table(page, path, compression="zstd")  # pyright: ignore[reportUnknownMemberType]
