"""Which tables the ingest reads, in which order, and how their columns map
to the warehouse's raw tables (DuckDB).

The column lists come from Ava's own table definitions, so the two can't
drift silently: a column Ava adds shows up here, and the warehouse's
schema-version check (slice 2) refuses a shape it doesn't know.
"""

from sqlalchemy import Boolean, Column, DateTime, Integer, String, Table, Uuid

from ava.metadata.tables import deletions, feedback, price_fetches, requests, steps

# Deletions come last, so a run removes what it just loaded for a deleted owner.
INGEST_ORDER: tuple[Table, ...] = (requests, steps, feedback, price_fetches, deletions)
# Tables with no owner: a deletion never touches them (price fetches name no one).
OWNERLESS_TABLES = frozenset({deletions.name, price_fetches.name})


def key_column(table: Table) -> Column[object]:
    """Each metadata table has a single-column primary key."""
    return next(iter(table.primary_key.columns))


def raw_table_name(table: Table) -> str:
    return f"raw_{table.name}"


def raw_column_type(column: Column[object]) -> str:
    """The column's DuckDB type in the raw tables. Ids stay text in raw; staging casts them."""
    column_type = column.type
    if isinstance(column_type, Uuid | String):
        return "VARCHAR"
    if isinstance(column_type, Boolean):
        return "BOOLEAN"
    if isinstance(column_type, Integer):
        return "BIGINT"
    if isinstance(column_type, DateTime):
        return "TIMESTAMPTZ"
    raise TypeError(f"no warehouse type for column {column.name} ({column_type!r}): add it here")


def raw_table_ddl(table: Table) -> str:
    key = key_column(table).name
    columns = [f"{column.name} {raw_column_type(column)}" for column in table.columns]
    column_list = ", ".join(columns)
    return (
        f"CREATE TABLE IF NOT EXISTS {raw_table_name(table)} ({column_list}, PRIMARY KEY ({key}))"
    )
