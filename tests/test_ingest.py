"""The ingest's pass bars (phase 3): re-runs, backfills, late rows, deletions, crashes."""

import uuid
from collections.abc import Iterator
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import duckdb
import pytest
from sqlalchemy import Table, func, select

from ava.metadata.records import Owner
from ava.metadata.tables import requests
from ava.metadata.vocabulary import OwnerKind, RequestStatus
from ava.metadata.writer import delete_owner_metadata, record_requests
from pipeline.ingest import run as ingest_run
from pipeline.ingest.run import IngestTarget, backfill, ingest
from pipeline.ingest.sources import INGEST_ORDER, raw_table_name
from pipeline.ingest.warehouse import EARLIEST_BOOKMARK, open_warehouse, read_bookmark
from tests.conftest import Databases
from tests.factories import T0, request
from tests.worlds import small_world
from world.generate import generate_world


@pytest.fixture
def ingest_target(databases: Databases, tmp_path: Path) -> Iterator[IngestTarget]:
    warehouse = open_warehouse(tmp_path / "warehouse.duckdb")
    try:
        yield IngestTarget(
            source=databases.pipeline, warehouse=warehouse, lake_dir=tmp_path / "lake"
        )
    finally:
        warehouse.close()


def _raw_rows(warehouse: duckdb.DuckDBPyConnection, table: Table) -> list[tuple[object, ...]]:
    return warehouse.execute(f"SELECT * FROM {raw_table_name(table)} ORDER BY ALL").fetchall()


def _snapshot(warehouse: duckdb.DuckDBPyConnection) -> dict[str, list[tuple[object, ...]]]:
    return {table.name: _raw_rows(warehouse, table) for table in INGEST_ORDER}


async def _source_count(databases: Databases, table: Table) -> int:
    async with databases.owner.connect() as connection:
        return await connection.scalar(select(func.count()).select_from(table)) or 0


async def test_every_source_row_lands_in_the_warehouse(
    databases: Databases, ingest_target: IngestTarget
) -> None:
    await generate_world(databases.app, small_world())
    await ingest(replace(ingest_target, page_size=50))
    for table in INGEST_ORDER:
        assert len(_raw_rows(ingest_target.warehouse, table)) == await _source_count(
            databases, table
        )


async def test_running_the_same_load_twice_changes_nothing(
    databases: Databases, ingest_target: IngestTarget
) -> None:
    await generate_world(databases.app, small_world())
    await ingest(ingest_target)
    before = _snapshot(ingest_target.warehouse)
    second_run = await ingest(ingest_target)
    assert _snapshot(ingest_target.warehouse) == before
    assert all(log.rows_inserted == 0 and log.rows_updated == 0 for log in second_run)


async def test_backfilling_a_loaded_range_makes_no_duplicates(
    databases: Databases, ingest_target: IngestTarget
) -> None:
    await generate_world(databases.app, small_world(days=2))
    await ingest(ingest_target)
    before = _snapshot(ingest_target.warehouse)
    bookmark = read_bookmark(ingest_target.warehouse, requests)
    await backfill(ingest_target, T0 - timedelta(days=1), T0 + timedelta(days=3))
    assert _snapshot(ingest_target.warehouse) == before
    assert read_bookmark(ingest_target.warehouse, requests) == bookmark


async def test_a_request_that_finishes_after_a_run_is_picked_up_next_run(
    databases: Databases, ingest_target: IngestTarget
) -> None:
    started = request(status=RequestStatus.RUNNING)
    async with databases.app.begin() as connection:
        await record_requests(connection, [started])
    await ingest(ingest_target)
    finished = started.model_copy(
        update={
            "status": RequestStatus.SUCCEEDED,
            "finished_at": T0,
            "updated_at": T0 + timedelta(minutes=1),
        }
    )
    async with databases.app.begin() as connection:
        await record_requests(connection, [finished])
    await ingest(ingest_target)
    rows = ingest_target.warehouse.execute("SELECT status FROM raw_requests").fetchall()
    assert rows == [("succeeded",)]


async def test_a_row_committed_late_within_the_lookback_is_caught(
    databases: Databases, ingest_target: IngestTarget
) -> None:
    async with databases.app.begin() as connection:
        await record_requests(connection, [request(at=T0)])
    await ingest(ingest_target)
    late = request(at=T0 - timedelta(minutes=10))  # older than the bookmark, inside 15 minutes
    async with databases.app.begin() as connection:
        await record_requests(connection, [late])
    await ingest(ingest_target)
    assert len(_raw_rows(ingest_target.warehouse, requests)) == 2


async def test_rows_sharing_one_updated_at_across_pages_are_all_read(
    databases: Databases, ingest_target: IngestTarget
) -> None:
    same_moment = [request(at=T0, status=RequestStatus.RUNNING) for _ in range(7)]
    async with databases.app.begin() as connection:
        await record_requests(connection, same_moment)
    logs = await ingest(replace(ingest_target, page_size=3))
    assert len(_raw_rows(ingest_target.warehouse, requests)) == 7
    assert logs[0].rows_read == 7


async def test_an_older_copy_never_replaces_a_newer_row(
    databases: Databases, ingest_target: IngestTarget
) -> None:
    newer = request(at=T0, status=RequestStatus.SUCCEEDED)
    async with databases.app.begin() as connection:
        await record_requests(connection, [newer])
    await ingest(ingest_target)
    ingest_target.warehouse.execute(
        "UPDATE raw_requests SET updated_at = updated_at + INTERVAL 1 HOUR"
    )
    await backfill(ingest_target, T0 - timedelta(days=1), T0 + timedelta(days=1))
    stored = ingest_target.warehouse.execute("SELECT updated_at FROM raw_requests").fetchone()
    assert stored is not None
    assert stored[0] > newer.updated_at


async def test_a_deleted_user_leaves_no_personal_rows_in_the_warehouse(
    databases: Databases, ingest_target: IngestTarget
) -> None:
    user_id, business_id = uuid.uuid4(), uuid.uuid4()
    personal, for_business = (
        request(user_id=user_id),
        request(user_id=user_id, business_id=business_id),
    )
    async with databases.app.begin() as connection:
        await record_requests(connection, [personal, for_business])
    await ingest(ingest_target)
    async with databases.app.begin() as connection:
        await delete_owner_metadata(
            connection, Owner(kind=OwnerKind.USER, owner_id=user_id), T0 + timedelta(hours=1)
        )
    await ingest(ingest_target)
    rows = ingest_target.warehouse.execute(
        "SELECT request_id, user_id FROM raw_requests"
    ).fetchall()
    assert rows == [(str(for_business.request_id), None)]


async def test_a_crash_before_the_commit_leaves_the_bookmark_where_it_was(
    databases: Databases, ingest_target: IngestTarget, monkeypatch: pytest.MonkeyPatch
) -> None:
    await generate_world(databases.app, small_world())

    def crash(*_: object) -> None:
        raise RuntimeError("simulated crash after the lake file, before the commit")

    monkeypatch.setattr(ingest_run, "save_bookmark", crash)
    with pytest.raises(RuntimeError, match="simulated crash"):
        await ingest(ingest_target)
    assert _raw_rows(ingest_target.warehouse, requests) == []
    monkeypatch.undo()
    await ingest(ingest_target)
    assert len(_raw_rows(ingest_target.warehouse, requests)) == await _source_count(
        databases, requests
    )


async def test_an_empty_source_reads_nothing_and_keeps_the_bookmark(
    ingest_target: IngestTarget,
) -> None:
    logs = await ingest(ingest_target)
    assert all(log.rows_read == 0 for log in logs)
    assert read_bookmark(ingest_target.warehouse, requests) == EARLIEST_BOOKMARK


async def test_a_deleted_business_leaves_none_of_its_rows(
    databases: Databases, ingest_target: IngestTarget
) -> None:
    business_id = uuid.uuid4()
    for_business, personal = request(business_id=business_id), request()
    async with databases.app.begin() as connection:
        await record_requests(connection, [for_business, personal])
    await ingest(ingest_target)
    owner = Owner(kind=OwnerKind.BUSINESS, owner_id=business_id)
    async with databases.app.begin() as connection:
        await delete_owner_metadata(connection, owner, T0 + timedelta(hours=1))
    await ingest(ingest_target)
    rows = ingest_target.warehouse.execute("SELECT request_id FROM raw_requests").fetchall()
    assert rows == [(str(personal.request_id),)]


def test_lake_files_are_written_per_table_and_day(tmp_path: Path) -> None:
    path = ingest_run.lake_file_path(tmp_path, requests, T0, "run-1", 2)
    assert path == tmp_path / "requests" / "date=2026-12-01" / "run-1-0002.parquet"
