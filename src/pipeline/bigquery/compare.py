"""Checks that BigQuery built the same marts as DuckDB: slice 8's "done when".

For each fact, dimension and mart table it compares the row count and one
fingerprint, a total that moves if the numbers inside move. dim_owner's
fingerprint is its smallest key, so it also proves both warehouses compute
the same pseudonyms. Totals of decimals are compared with a tolerance:
adding the same numbers in a different order can change the last digits.
"""

import math
from collections.abc import Callable
from dataclasses import dataclass

import duckdb
from google.cloud import bigquery

# What each table's fingerprint adds up. Each total moves if its table's numbers move.
FINGERPRINTS: dict[str, str] = {
    "fct_requests": "sum(cost_microusd)",
    "fct_steps": "sum(latency_ms)",
    "dim_owner": "min(owner_key)",
    "dim_date": "max(day_of_week) + count(distinct month_name)",
    "mart_failure_rate": "sum(failed)",
    "mart_cost": "sum(estimated_cost_usd)",
    "mart_retries": "sum(rescued)",
    "mart_latency": "sum(p95_ms)",
    "mart_failure_labels": "count(distinct rule_label)",
    "mart_accuracy": "sum(thumbs_up)",
    "mart_refusals": "sum(refusals)",
    "mart_cache": "sum(cache_hits)",
    "mart_price_freshness": "sum(fetches_tried) + sum(fresh_share)",
}
RELATIVE_TOLERANCE = 1e-9

Measure = tuple[int, object]
Query = Callable[[str], Measure]


@dataclass(frozen=True)
class TableCheck:
    table: str
    duckdb: Measure
    bigquery: Measure

    @property
    def matches(self) -> bool:
        (duckdb_rows, duckdb_total), (bigquery_rows, bigquery_total) = self.duckdb, self.bigquery
        return duckdb_rows == bigquery_rows and _same_total(duckdb_total, bigquery_total)


def _same_total(left: object, right: object) -> bool:
    if isinstance(left, int | float) and isinstance(right, int | float):
        return math.isclose(left, right, rel_tol=RELATIVE_TOLERANCE)
    return left == right


def measure_sql(table: str, qualified_name: str) -> str:
    # Both parts are this module's own constants and table names, never input.
    return f"SELECT count(*), {FINGERPRINTS[table]} FROM {qualified_name}"  # noqa: S608


def duckdb_query(warehouse: duckdb.DuckDBPyConnection) -> Query:
    def run(sql: str) -> Measure:
        row = warehouse.execute(sql).fetchone()
        assert row is not None  # an aggregate always returns one row
        return int(row[0]), row[1]

    return run


def bigquery_query(client: bigquery.Client) -> Query:
    def run(sql: str) -> Measure:
        row = next(iter(client.query(sql).result()))
        return int(row[0]), row[1]

    return run


def compare_warehouses(
    in_duckdb: Query, in_bigquery: Query, bigquery_dataset: str
) -> list[TableCheck]:
    """bigquery_dataset is `project.dataset`; DuckDB's tables need no prefix."""
    return [
        TableCheck(
            table,
            in_duckdb(measure_sql(table, table)),
            in_bigquery(measure_sql(table, f"`{bigquery_dataset}.{table}`")),
        )
        for table in FINGERPRINTS
    ]
