"""The lake folder dlt loads into (D45): dlt makes it itself and refuses one it didn't make,
so an empty folder is handed over and a lake from the hand-built ingest stops the run with
what to do, instead of a FileExistsError deep in dlt's load step."""

from dataclasses import replace

import pytest

from pipeline.ingest.run import IngestTarget, OldLakeError, ingest
from tests.conftest import Databases
from tests.support.worlds import small_world
from world.generate import generate_world


async def test_an_empty_lake_folder_is_handed_to_dlt(
    databases: Databases, ingest_target: IngestTarget
) -> None:
    await generate_world(databases.app, small_world())
    ingest_target.lake_dir.mkdir()  # as a fresh volume or a hand-made folder leaves it
    await ingest(replace(ingest_target, page_size=50))
    assert any(ingest_target.lake_dir.rglob("*.parquet"))


async def test_a_lake_from_before_dlt_stops_the_run_and_says_what_to_do(
    databases: Databases, ingest_target: IngestTarget
) -> None:
    await generate_world(databases.app, small_world())
    old = ingest_target.lake_dir / "requests" / "date=2026-12-05"
    old.mkdir(parents=True)
    (old / "part-0.parquet").write_bytes(b"from the hand-built ingest")
    with pytest.raises(OldLakeError, match="Move it aside"):
        await ingest(ingest_target)
    assert (old / "part-0.parquet").exists()  # nothing of the old lake is touched


async def test_a_lake_dlt_made_is_used_again(
    databases: Databases, ingest_target: IngestTarget
) -> None:
    await generate_world(databases.app, small_world())
    await ingest(ingest_target)
    await ingest(ingest_target)  # the second run finds dlt's own folder and carries on
