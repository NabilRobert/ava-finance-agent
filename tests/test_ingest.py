"""The ingest's pass bars (phase 3), on dlt (D45): re-runs, backfills, late rows,
deletions, a run that stops before its deletions, and the schema check."""

import uuid
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import duckdb
import pytest
from sqlalchemy import Table, func, select, text

from ava.metadata.records import Owner
from ava.metadata.tables import requests
from ava.metadata.vocabulary import OwnerKind, RequestStatus
from ava.metadata.writer import delete_owner_metadata, record_requests
from pipeline.ingest import run as ingest_run
from pipeline.ingest.compaction import rewrite_lake
from pipeline.ingest.run import IngestTarget, backfill, ingest
from pipeline.ingest.sources import INGEST_ORDER, raw_table_name
from tests.conftest import Databases
from tests.support.factories import T0, request
from tests.support.worlds import small_world
from world.generate import generate_world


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
    await ingest(ingest_target)
    assert _snapshot(ingest_target.warehouse) == before


async def test_backfilling_a_loaded_range_makes_no_duplicates(
    databases: Databases, ingest_target: IngestTarget
) -> None:
    await generate_world(databases.app, small_world(days=2))
    await ingest(ingest_target)
    before = _snapshot(ingest_target.warehouse)
    await backfill(ingest_target, T0 - timedelta(days=1), T0 + timedelta(days=3))
    assert _snapshot(ingest_target.warehouse) == before


async def test_a_backfill_leaves_the_cursor_where_it_was(
    databases: Databases, ingest_target: IngestTarget
) -> None:
    async with databases.app.begin() as connection:
        await record_requests(connection, [request(at=T0)])
    await ingest(ingest_target)  # the cursor is at T0
    async with databases.app.begin() as connection:
        await record_requests(connection, [request(at=T0 + timedelta(days=2))])
    await backfill(ingest_target, T0 - timedelta(days=1), T0 + timedelta(days=3))
    # Between the cursor and the row the backfill read: had the backfill moved the cursor
    # to that row, the next run would start after this one and never read it.
    async with databases.app.begin() as connection:
        await record_requests(connection, [request(at=T0 + timedelta(days=1))])
    await ingest(ingest_target)
    assert len(_raw_rows(ingest_target.warehouse, requests)) == 3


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


async def test_a_run_that_stops_before_its_deletions_deletes_on_the_next_run(
    databases: Databases, ingest_target: IngestTarget, monkeypatch: pytest.MonkeyPatch
) -> None:
    user_id = uuid.uuid4()
    async with databases.app.begin() as connection:
        await record_requests(connection, [request(user_id=user_id)])
    await ingest(ingest_target)
    async with databases.app.begin() as connection:
        await delete_owner_metadata(
            connection, Owner(kind=OwnerKind.USER, owner_id=user_id), T0 + timedelta(hours=1)
        )

    def crash(*_: object) -> int:
        raise RuntimeError("simulated crash after the load, before the deletions")

    monkeypatch.setattr(ingest_run, "apply_all_deletions", crash)
    with pytest.raises(RuntimeError, match="simulated crash"):
        await ingest(ingest_target)
    monkeypatch.undo()
    await ingest(ingest_target)  # reads nothing new, and applies every deletion again
    assert _raw_rows(ingest_target.warehouse, requests) == []


async def test_an_empty_source_reads_nothing(ingest_target: IngestTarget) -> None:
    logs = await ingest(ingest_target)
    assert all(log.rows_read == 0 for log in logs)


async def test_a_new_source_column_is_refused(
    databases: Databases, ingest_target: IngestTarget
) -> None:
    async with databases.app.begin() as connection:
        await record_requests(connection, [request(at=T0)])
    await ingest(ingest_target)
    async with databases.owner.begin() as connection:
        await connection.execute(text("ALTER TABLE requests ADD COLUMN surprise text"))
    async with databases.app.begin() as connection:
        await record_requests(connection, [request(at=T0 + timedelta(hours=1))])
    with pytest.raises(Exception, match=r"(?i)contract|frozen|freeze"):
        await ingest(ingest_target)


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


async def test_lake_files_are_written_per_table_and_day(
    databases: Databases, ingest_target: IngestTarget
) -> None:
    async with databases.app.begin() as connection:
        await record_requests(connection, [request(at=T0)])
    await ingest(ingest_target)
    today = datetime.now(UTC).date().isoformat()
    files = list((ingest_target.lake_dir / "requests" / f"date={today}").glob("*.parquet"))
    assert len(files) == 1


async def test_a_compacted_lake_file_never_brings_back_an_older_row(
    databases: Databases, ingest_target: IngestTarget
) -> None:
    started = request(status=RequestStatus.RUNNING)
    async with databases.app.begin() as connection:
        await record_requests(connection, [started])
    await ingest(ingest_target)
    # That load as if it were yesterday's: its day is closed, so the compaction rewrites it.
    today = datetime.now(UTC).date()
    folders = ingest_target.lake_dir / "requests"
    (folders / f"date={today.isoformat()}").rename(
        folders / f"date={(today - timedelta(days=1)).isoformat()}"
    )
    finished = started.model_copy(
        update={"status": RequestStatus.SUCCEEDED, "updated_at": T0 + timedelta(minutes=1)}
    )
    async with databases.app.begin() as connection:
        await record_requests(connection, [finished])
    await ingest(ingest_target)
    # An hour on, so the lookback no longer re-reads the finished copy alongside the old one.
    async with databases.app.begin() as connection:
        await record_requests(connection, [request(at=T0 + timedelta(hours=1))])
    await ingest(ingest_target)
    rewrite_lake(ingest_target.warehouse, ingest_target.lake_dir, today=today)
    await ingest(ingest_target)  # the rewritten file, with the older copy, is new on disk
    status = ingest_target.warehouse.execute(
        "SELECT status FROM raw_requests WHERE request_id = ?", [str(started.request_id)]
    ).fetchall()
    assert status == [("succeeded",)]
