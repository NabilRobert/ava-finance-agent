"""Which tables the ingest reads, in which order, and how their columns map
to the lake (Parquet) and the warehouse (DuckDB).

The column lists come from Ava's own table definitions, so the two can't
drift silently: a column Ava adds shows up here, and the warehouse's
schema-version check (slice 2) refuses a shape it doesn't know.
"""

from enum import Enum
from uuid import UUID

import pyarrow as pa
from sqlalchemy import Boolean, Column, DateTime, Integer, String, Table, Uuid

from ava.metadata.tables import deletions, feedback, requests, steps

# Deletions come last, so a run removes what it just loaded for a deleted owner.
INGEST_ORDER: tuple[Table, ...] = (requests, steps, feedback, deletions)


def key_column(table: Table) -> Column[object]:
    """Each metadata table has a single-column primary key."""
    return next(iter(table.primary_key.columns))


def raw_table_name(table: Table) -> str:
    return f"raw_{table.name}"


def _column_types(column: Column[object]) -> tuple[str, pa.DataType]:
    """(DuckDB type, Arrow type). Ids stay text in raw; staging casts them."""
    column_type = column.type
    if isinstance(column_type, Uuid | String):
        return "VARCHAR", pa.string()
    if isinstance(column_type, Boolean):
        return "BOOLEAN", pa.bool_()
    if isinstance(column_type, Integer):
        return "BIGINT", pa.int64()
    if isinstance(column_type, DateTime):
        return "TIMESTAMPTZ", pa.timestamp("us", tz="UTC")
    raise TypeError(f"no warehouse type for column {column.name} ({column_type!r}): add it here")


def arrow_schema(table: Table) -> pa.Schema:
    return pa.schema([(column.name, _column_types(column)[1]) for column in table.columns])


def raw_table_ddl(table: Table) -> str:
    key = key_column(table).name
    columns = [f"{column.name} {_column_types(column)[0]}" for column in table.columns]
    column_list = ", ".join(columns)
    return (
        f"CREATE TABLE IF NOT EXISTS {raw_table_name(table)} ({column_list}, PRIMARY KEY ({key}))"
    )


def lake_value(value: object) -> object:
    """A source value as Parquet stores it: ids and vocabulary words as text."""
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, Enum):
        return value.value
    return value
