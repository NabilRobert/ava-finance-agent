"""The burst bar on the pipeline's side (phase 3): does the 10x hour make the dashboard lag?

Writes two synthetic days with a 10x hour (N6: about 500 users, 3,000 requests a day),
loads everything before the hour ahead of the burst, then times three hourly runs, the
hour before the burst, the burst hour and the hour after, each the same code the hourly
job runs: the ingest of that hour, then `dbt build`. No model is called; $0.

    uv run python scripts/bench_pipeline.py      # needs the test Postgres (make test-db)

The result goes to data/benchmark/pipeline.json and is printed as a table.
"""

import asyncio
import json
import tempfile
import time
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

import typer
from bench_database import benchmark_database, role_url
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from pipeline.ingest.run import IngestTarget, backfill
from pipeline.ingest.warehouse import open_warehouse
from pipeline.transform import build_marts
from world.generate import WorldPlan, generate_world

START = datetime(2026, 12, 1, tzinfo=UTC)
BURST_HOUR = datetime(2026, 12, 2, 12, tzinfo=UTC)
DAYS = 2
SEED = 7
ONE_HOUR = timedelta(hours=1)
RUN_INTERVAL = timedelta(hours=1)  # the hourly job (definitions.py: HOURLY_CRON)
OUTPUT = Path("data/benchmark/pipeline.json")


@dataclass(frozen=True)
class HourlyRun:
    hour: str
    requests_read: int
    steps_read: int
    ingest_seconds: float
    dbt_seconds: float
    # A request arriving just after a run waits for the next one, then for that run.
    worst_lag_minutes: float


async def _timed_run(
    source: AsyncEngine, warehouse_path: Path, lake: Path, hour: datetime
) -> HourlyRun:
    began = time.perf_counter()
    warehouse = open_warehouse(warehouse_path)
    try:
        logs = await backfill(IngestTarget(source, warehouse, lake), hour, hour + ONE_HOUR)
    finally:
        warehouse.close()
    ingested = time.perf_counter()
    if not build_marts(warehouse_path):
        raise RuntimeError(f"dbt build failed for the hour {hour:%Y-%m-%d %H:00}")
    built = time.perf_counter()
    read = {log.table_name: log.rows_read for log in logs}
    worst_lag = RUN_INTERVAL + timedelta(seconds=built - began)
    return HourlyRun(
        hour=f"{hour:%Y-%m-%d %H:00}",
        requests_read=read["requests"],
        steps_read=read["steps"],
        ingest_seconds=round(ingested - began, 2),
        dbt_seconds=round(built - ingested, 2),
        worst_lag_minutes=round(worst_lag.total_seconds() / 60, 1),
    )


async def _measure(database: str, scratch: Path) -> list[HourlyRun]:
    app = create_async_engine(role_url("ava_app", database))
    source = create_async_engine(role_url("ava_pipeline", database))
    warehouse_path, lake = scratch / "warehouse.duckdb", scratch / "lake"
    try:
        await generate_world(
            app, WorldPlan(start=START, days=DAYS, seed=SEED, burst_hour=BURST_HOUR)
        )
        before = BURST_HOUR - ONE_HOUR
        warehouse = open_warehouse(warehouse_path)
        try:
            await backfill(IngestTarget(source, warehouse, lake), START - ONE_HOUR, before)
        finally:
            warehouse.close()
        build_marts(warehouse_path)
        hours = (before, BURST_HOUR, BURST_HOUR + ONE_HOUR)
        return [await _timed_run(source, warehouse_path, lake, hour) for hour in hours]
    finally:
        await app.dispose()
        await source.dispose()


async def _main() -> list[HourlyRun]:
    async with benchmark_database("ava_bench_pipeline") as database:
        with tempfile.TemporaryDirectory() as scratch:
            return await _measure(database, Path(scratch))


def main() -> None:
    runs = asyncio.run(_main())
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps([asdict(run) for run in runs], indent=1))
    typer.echo("| Hour | Requests | Steps | Ingest s | dbt s | Worst lag (min) |")
    typer.echo("|---|---|---|---|---|---|")
    for run in runs:
        typer.echo(
            f"| {run.hour} | {run.requests_read} | {run.steps_read} | {run.ingest_seconds} "
            f"| {run.dbt_seconds} | {run.worst_lag_minutes} |"
        )


if __name__ == "__main__":
    typer.run(main)
