"""`ava-pipeline bigquery load | build | compare`: the BigQuery target, step by step.

The Google libraries are imported inside each command, not at the top: they
are an optional extra, and the rest of `ava-pipeline` must work without them.
"""

import importlib
import tempfile
from pathlib import Path

import duckdb
import typer

from pipeline.bigquery.settings import BigQuerySettings
from pipeline.ingest.warehouse import WAREHOUSE_CONFIG
from pipeline.settings import Settings
from pipeline.synthetic_owners import require_only_synthetic
from pipeline.transform import run_dbt

bigquery_app = typer.Typer(
    no_args_is_help=True, help="The same marts in BigQuery's sandbox, from synthetic data (D29)."
)


def _open_warehouse(settings: Settings) -> duckdb.DuckDBPyConnection:
    return duckdb.connect(str(settings.warehouse_path), read_only=True, config=WAREHOUSE_CONFIG)


def _require_google_libraries() -> None:
    try:
        importlib.import_module("google.cloud.bigquery")
    except ImportError as error:
        raise RuntimeError(
            "BigQuery support isn't installed: run `uv sync --extra bigquery`"
        ) from error


@bigquery_app.command(name="load")
def load_command() -> None:
    """Copy the warehouse's raw tables to BigQuery, if every row is synthetic."""
    _require_google_libraries()
    from pipeline.bigquery.client import open_client
    from pipeline.bigquery.load import load_raw_tables

    settings, bigquery_settings = Settings(), BigQuerySettings()
    with _open_warehouse(settings) as warehouse, tempfile.TemporaryDirectory() as folder:
        require_only_synthetic(warehouse, settings.synthetic_owners_path)
        client = open_client(bigquery_settings)
        loaded = load_raw_tables(warehouse, client, bigquery_settings.raw_dataset, Path(folder))
    for table, rows in loaded.items():
        typer.echo(f"{table:<14} loaded {rows:>8} rows")


@bigquery_app.command(name="build")
def build_command() -> None:
    """Build the marts in BigQuery with dbt's bigquery target, checks included."""
    environment = BigQuerySettings().dbt_environment()
    if not run_dbt(Settings().warehouse_path, "build", "--target", "bigquery", extra=environment):
        raise typer.Exit(code=1)


@bigquery_app.command(name="compare")
def compare_command() -> None:
    """Fail unless BigQuery's marts match DuckDB's, table by table."""
    _require_google_libraries()
    from pipeline.bigquery.client import open_client
    from pipeline.bigquery.compare import bigquery_query, compare_warehouses, duckdb_query

    bigquery_settings = BigQuerySettings()
    client = open_client(bigquery_settings)
    dataset = f"{bigquery_settings.require_project()}.{bigquery_settings.dataset}"
    with _open_warehouse(Settings()) as warehouse:
        checks = compare_warehouses(duckdb_query(warehouse), bigquery_query(client), dataset)
    for check in checks:
        verdict = "same" if check.matches else "DIFFERENT"
        typer.echo(
            f"{check.table:<20} {verdict:<9} duckdb {check.duckdb}  bigquery {check.bigquery}"
        )
    if not all(check.matches for check in checks):
        raise typer.Exit(code=1)
