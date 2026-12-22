"""The nightly lake job: compaction, the deletion rewrite and the audit (phase 4, N8)."""

import uuid
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import duckdb

from ava.metadata.records import Owner
from ava.metadata.vocabulary import OwnerKind, PriceGroup
from ava.metadata.writer import delete_owner_metadata, record_requests, record_steps
from pipeline.ingest.audit import count_leftovers
from pipeline.ingest.compaction import rewrite_lake
from pipeline.ingest.run import IngestTarget, ingest
from tests.conftest import Databases
from tests.support.factories import T0, request, step
from tests.support.worlds import small_world
from world.generate import generate_world
from world.prices import FETCHES_PER_DAY

# Lake folders are named by the day the ingest ran; the tests' ingests all run today.
TOMORROW = datetime.now(UTC).date() + timedelta(days=1)


def _lake_files(lake_dir: Path, table_name: str) -> list[Path]:
    return sorted((lake_dir / table_name).glob("date=*/*.parquet"))


def _lake_rows(lake_dir: Path, table_name: str, columns: str) -> list[tuple[object, ...]]:
    files = [str(path) for path in _lake_files(lake_dir, table_name)]
    return duckdb.execute(
        f"SELECT {columns} FROM read_parquet(?, hive_partitioning = false) ORDER BY ALL",
        [files],
    ).fetchall()


async def test_a_closed_day_becomes_one_file_per_table_without_duplicates(
    databases: Databases, ingest_target: IngestTarget
) -> None:
    await generate_world(databases.app, small_world())
    await ingest(replace(ingest_target, page_size=40))
    await ingest(ingest_target)  # the lookback writes some rows a second time
    rewrite_lake(ingest_target.warehouse, ingest_target.lake_dir, TOMORROW)
    for table_name in ("requests", "steps", "feedback", "price_fetches"):
        assert len(_lake_files(ingest_target.lake_dir, table_name)) == 1
    lake_ids = _lake_rows(ingest_target.lake_dir, "requests", "request_id")
    raw_ids = ingest_target.warehouse.execute(
        "SELECT request_id FROM raw_requests ORDER BY ALL"
    ).fetchall()
    assert lake_ids == raw_ids


async def test_rewriting_again_changes_nothing(
    databases: Databases, ingest_target: IngestTarget
) -> None:
    await generate_world(databases.app, small_world())
    await ingest(replace(ingest_target, page_size=40))
    first = rewrite_lake(ingest_target.warehouse, ingest_target.lake_dir, TOMORROW)
    second = rewrite_lake(ingest_target.warehouse, ingest_target.lake_dir, TOMORROW)
    assert (first.folders_rewritten > 0, second.folders_rewritten) == (True, 0)


async def test_todays_folder_is_left_for_tonight(
    databases: Databases, ingest_target: IngestTarget
) -> None:
    await generate_world(databases.app, small_world())
    await ingest(replace(ingest_target, page_size=40))
    today = datetime.now(UTC).date()
    summary = rewrite_lake(ingest_target.warehouse, ingest_target.lake_dir, today)
    assert summary.folders_rewritten == 0


def _move_to_an_earlier_day(lake_dir: Path) -> None:
    today = f"date={datetime.now(UTC).date().isoformat()}"
    earlier = f"date={(datetime.now(UTC).date() - timedelta(days=3)).isoformat()}"
    for folder in lake_dir.glob(f"*/{today}"):
        folder.rename(folder.parent / earlier)


async def _a_deleted_user(databases: Databases, target: IngestTarget) -> tuple[str, str, str]:
    """A user with a personal request (with a step) and a business one, then deleted.
    Returns (personal request id, business request id, user id)."""
    user_id = uuid.uuid4()
    personal = request(user_id=user_id)
    for_business = request(user_id=user_id, business_id=uuid.uuid4())
    async with databases.app.begin() as connection:
        await record_requests(connection, [personal, for_business, request()])
        await record_steps(connection, [step(personal), step(for_business)])
    await ingest(target)
    _move_to_an_earlier_day(target.lake_dir)  # as if the deletion came days later
    owner = Owner(kind=OwnerKind.USER, owner_id=user_id)
    async with databases.app.begin() as connection:
        await delete_owner_metadata(connection, owner, T0 + timedelta(hours=1))
    await ingest(target)
    return str(personal.request_id), str(for_business.request_id), str(user_id)


async def test_a_deleted_users_rows_leave_the_lake(
    databases: Databases, ingest_target: IngestTarget
) -> None:
    personal, for_business, user_id = await _a_deleted_user(databases, ingest_target)
    rewrite_lake(ingest_target.warehouse, ingest_target.lake_dir, TOMORROW)
    lake = ingest_target.lake_dir
    requests_left = _lake_rows(lake, "requests", "request_id, user_id")
    assert personal not in {row[0] for row in requests_left}
    assert (for_business, None) in requests_left
    assert user_id not in {row[1] for row in requests_left}
    # The lookback copies rows into later folders too; readers keep the newest of each.
    assert {row[0] for row in _lake_rows(lake, "steps", "request_id")} == {for_business}


async def test_the_audit_counts_rows_left_before_the_rewrite_and_none_after(
    databases: Databases, ingest_target: IngestTarget
) -> None:
    await _a_deleted_user(databases, ingest_target)
    warehouse, lake = ingest_target.warehouse, ingest_target.lake_dir
    before = count_leftovers(warehouse, lake, TOMORROW)
    rewrite_lake(warehouse, lake, TOMORROW)
    after = count_leftovers(warehouse, lake, TOMORROW)
    assert before["lake requests"] == 2  # the personal request, and the business one's user id
    assert before["warehouse raw_requests"] == 0  # the hourly ingest already removed them
    assert set(after.values()) == {0}


async def test_price_fetches_have_no_owner_and_stay_through_a_deletion_rewrite(
    databases: Databases, ingest_target: IngestTarget
) -> None:
    await generate_world(databases.app, small_world())  # one person leaves at the day's end
    await ingest(ingest_target)
    rewrite_lake(ingest_target.warehouse, ingest_target.lake_dir, TOMORROW)
    lake_ids = _lake_rows(ingest_target.lake_dir, "price_fetches", "fetch_id")
    raw_ids = ingest_target.warehouse.execute(
        "SELECT fetch_id FROM raw_price_fetches ORDER BY ALL"
    ).fetchall()
    assert len(lake_ids) == FETCHES_PER_DAY * len(PriceGroup)
    assert lake_ids == raw_ids


def test_an_empty_lake_has_nothing_to_rewrite_or_audit(tmp_path: Path) -> None:
    warehouse = duckdb.connect()
    warehouse.execute("CREATE TABLE raw_deletions (owner_kind VARCHAR, owner_id VARCHAR)")
    for name in ("raw_requests", "raw_steps", "raw_feedback"):
        warehouse.execute(
            f"CREATE TABLE {name} (request_id VARCHAR, user_id VARCHAR, business_id VARCHAR)"
        )
    summary = rewrite_lake(warehouse, tmp_path / "lake", date(2026, 12, 2))
    assert summary.folders_rewritten == 0
    assert set(count_leftovers(warehouse, tmp_path / "lake", date(2026, 12, 2)).values()) == {0}
