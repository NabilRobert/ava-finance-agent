"""The dbt layers: marts build from an ingested world, and block checks stop bad loads."""

from datetime import timedelta
from pathlib import Path

import duckdb
import pytest
from sqlalchemy import DateTime

from ava.content.asset_tables import (
    custom_holding_kinds,
    holding_amounts,
    holding_drafts,
    holdings,
)
from ava.metadata.vocabulary import HoldingKind, RequestKind
from ava.metadata.writer import record_requests
from pipeline.ingest.run import IngestTarget, ingest
from pipeline.ingest.sources import INGEST_ORDER
from pipeline.ingest.warehouse import WAREHOUSE_CONFIG
from pipeline.transform import build_marts
from world.generate import generate_world

from ..conftest import Databases
from ..support.factories import T0, request
from ..support.worlds import small_world

# dbt writes its target and logs per test process, not into transform/ (tests/conftest.py).
pytestmark = pytest.mark.usefixtures("dbt_writes_to_worker_folder")

# Columns only the holdings tables have: a person's holding names, kinds, notes, days and
# amounts. None may appear anywhere in the warehouse (phase 4, section 6). Record times
# (created_at) say nothing about a holding, and dlt's own tables have one.
METADATA_COLUMNS = {column.name for table in INGEST_ORDER for column in table.columns}
HOLDING_CONTENT_COLUMNS = {
    column.name
    for table in (holdings, holding_amounts, holding_drafts, custom_holding_kinds)
    for column in table.columns
    if not isinstance(column.type, DateTime)
} - METADATA_COLUMNS

MART_AND_FACT_TABLES = (
    "fct_requests", "fct_steps", "dim_owner", "mart_failure_rate", "mart_cost", "mart_retries",
    "mart_latency", "mart_failure_labels", "mart_accuracy", "mart_refusals", "mart_cache",
    "mart_price_freshness",
)  # fmt: skip


def _query(warehouse_path: Path, sql: str) -> list[tuple[object, ...]]:
    # UTC, so day and hour casts in these queries match the marts.
    with duckdb.connect(str(warehouse_path), config=WAREHOUSE_CONFIG) as connection:
        return connection.execute(sql).fetchall()


async def _ingest_and_close(target: IngestTarget) -> None:
    """dbt opens the warehouse file itself, so the ingest's connection must let go first."""
    await ingest(target)
    target.warehouse.close()


async def test_the_marts_build_from_an_ingested_world(
    databases: Databases, ingest_target: IngestTarget, warehouse_path: Path
) -> None:
    await generate_world(databases.app, small_world())
    await _ingest_and_close(ingest_target)
    assert build_marts(warehouse_path)
    refused = _query(warehouse_path, "SELECT count(*) FROM fct_requests WHERE status = 'refused'")
    counted = _query(warehouse_path, "SELECT coalesce(sum(refusals), 0) FROM mart_refusals")
    assert refused == counted
    failed = _query(warehouse_path, "SELECT count(*) FROM fct_requests WHERE status = 'failed'")
    assert failed == _query(warehouse_path, "SELECT count(*) FROM mart_failure_labels")


@pytest.mark.parametrize("key", ["", "CHANGE_ME"])
async def test_the_marts_refuse_to_build_without_a_real_pseudonym_key(
    databases: Databases,
    ingest_target: IngestTarget,
    warehouse_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capfd: pytest.CaptureFixture[str],
    key: str,
) -> None:
    await generate_world(databases.app, small_world())
    await _ingest_and_close(ingest_target)
    monkeypatch.setenv("AVA_OWNER_PSEUDONYM_KEY", key)

    assert not build_marts(warehouse_path)
    assert "AVA_OWNER_PSEUDONYM_KEY is not set" in capfd.readouterr().out


async def test_an_unknown_schema_version_blocks_the_marts(
    databases: Databases, ingest_target: IngestTarget, warehouse_path: Path
) -> None:
    await generate_world(databases.app, small_world())
    await _ingest_and_close(ingest_target)
    assert build_marts(warehouse_path)
    before = _query(warehouse_path, "SELECT count(*) FROM fct_requests")
    with duckdb.connect(str(warehouse_path), config=WAREHOUSE_CONFIG) as connection:
        connection.execute(
            "INSERT INTO raw_requests SELECT * REPLACE (gen_random_uuid()::varchar AS request_id, "
            "2 AS schema_version) FROM raw_requests LIMIT 1"
        )
    assert not build_marts(warehouse_path)
    assert _query(warehouse_path, "SELECT count(*) FROM fct_requests") == before


async def test_days_are_utc_whatever_the_machine_zone(
    databases: Databases, ingest_target: IngestTarget, warehouse_path: Path
) -> None:
    late_evening_utc = T0 + timedelta(hours=23, minutes=30)
    async with databases.app.begin() as connection:
        await record_requests(connection, [request(at=late_evening_utc)])
    await _ingest_and_close(ingest_target)
    assert build_marts(warehouse_path)
    assert _query(warehouse_path, "SELECT day::varchar FROM fct_requests") == [("2026-12-01",)]


async def test_no_owner_id_reaches_the_marts(
    databases: Databases, ingest_target: IngestTarget, warehouse_path: Path
) -> None:
    await generate_world(databases.app, small_world())
    await _ingest_and_close(ingest_target)
    assert build_marts(warehouse_path)
    names = ", ".join(f"'{table}'" for table in MART_AND_FACT_TABLES)
    id_columns = _query(
        warehouse_path,
        "SELECT table_name, column_name FROM information_schema.columns "
        f"WHERE table_name IN ({names}) AND column_name IN ('user_id', 'business_id', 'owner_id')",
    )
    assert id_columns == []


async def test_no_holding_content_reaches_the_warehouse(
    databases: Databases, ingest_target: IngestTarget, warehouse_path: Path
) -> None:
    await generate_world(databases.app, small_world())
    await _ingest_and_close(ingest_target)
    assert build_marts(warehouse_path)
    own_columns = "SELECT column_name FROM duckdb_columns() WHERE NOT internal"  # not DuckDB's
    columns = {row[0] for row in _query(warehouse_path, own_columns)}
    assert columns & HOLDING_CONTENT_COLUMNS == set()
    kinds = {
        str(row[0]) for row in _query(warehouse_path, "SELECT DISTINCT kind FROM fct_requests")
    }
    assert {RequestKind.HOLDING_DRAFT, RequestKind.HOLDING_CONFIRM} <= kinds  # holdings did run
    assert kinds.isdisjoint(set(HoldingKind))
