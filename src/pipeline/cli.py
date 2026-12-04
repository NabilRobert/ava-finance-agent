"""The `ava-pipeline` command: generate synthetic data, ingest, backfill.

ava-pipeline generate --start 2026-12-01 --days 7 --burst 2026-12-05T12:00
ava-pipeline ingest
ava-pipeline backfill --since 2026-12-01 --until 2026-12-08
ava-pipeline alert-test   # one alert on purpose, to the admin's Telegram
"""

import asyncio
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated

import typer
from sqlalchemy.ext.asyncio import create_async_engine

from pipeline.alerts import TelegramAlerts, alerts_from
from pipeline.ingest.run import IngestTarget, backfill, ingest
from pipeline.ingest.warehouse import RunLog, open_warehouse
from pipeline.settings import Settings
from pipeline.tracing import configure_tracing, traced
from pipeline.transform import build_marts, check_freshness
from world.generate import WorldPlan, WorldSummary, generate_world

TEST_ALERT = "🟢 Ava pipeline: a test alert, fired on purpose with `ava-pipeline alert-test`."

app = typer.Typer(no_args_is_help=True, help="Ava's synthetic world and the metadata pipeline.")


@app.callback()
def start_tracing(context: typer.Context) -> None:
    """Exports spans when OTEL_EXPORTER_OTLP_ENDPOINT is set, and flushes them on exit."""
    provider = configure_tracing()
    if provider is not None:
        context.call_on_close(provider.shutdown)


DateOption = Annotated[datetime, typer.Option(formats=["%Y-%m-%d", "%Y-%m-%dT%H:%M"])]


def _utc(moment: datetime) -> datetime:
    """Dates on the command line are read as UTC."""
    return moment.replace(tzinfo=UTC)


def _print_logs(logs: list[RunLog]) -> None:
    for log in logs:
        typer.echo(
            f"{log.table_name:<10} read {log.rows_read:>7}  inserted {log.rows_inserted:>7}  "
            f"updated {log.rows_updated:>6}  deleted {log.rows_deleted:>6}"
        )


@app.command()
def generate(
    start: DateOption,
    days: int = 7,
    seed: int = 7,
    burst: Annotated[datetime | None, typer.Option(formats=["%Y-%m-%dT%H:%M"])] = None,
) -> None:
    """Write a seeded synthetic world into Ava's metadata tables."""
    plan = WorldPlan(
        start=_utc(start), days=days, seed=seed, burst_hour=_utc(burst) if burst else None
    )
    summary = asyncio.run(_generate(plan))
    typer.echo(
        f"wrote {summary.requests} requests, {summary.steps} steps, "
        f"{summary.feedback} feedback, {summary.deletions} deletions"
    )


async def _generate(plan: WorldPlan) -> WorldSummary:
    engine = create_async_engine(Settings().require_app_url())
    try:
        return await generate_world(engine, plan)
    finally:
        await engine.dispose()


@app.command(name="ingest")
def ingest_command() -> None:
    """Run one incremental ingest: every table from its bookmark."""
    _print_logs(asyncio.run(_run(None)))


@app.command()
def transform() -> None:
    """Build the marts with dbt; a failed block check leaves the marts as they were."""
    _exit_unless(_build(Settings().warehouse_path))


@app.command()
def run() -> None:
    """Ingest, then transform: one scheduled run, as one trace."""
    with traced("pipeline run"):
        _print_logs(asyncio.run(_run(None)))
        succeeded = _build(Settings().warehouse_path)
    _exit_unless(succeeded)


@app.command()
def freshness() -> None:
    """Fail if Ava's newest row is more than 2 hours old."""
    _exit_unless(check_freshness(Settings().warehouse_path))


def _build(warehouse_path: Path) -> bool:
    with traced("dbt build") as span:
        succeeded = build_marts(warehouse_path)
        span.set_attribute("ava_pipeline.succeeded", succeeded)
    return succeeded


def _exit_unless(succeeded: bool) -> None:
    if not succeeded:
        raise typer.Exit(code=1)


@app.command(name="alert-test")
def alert_test() -> None:
    """Send one alert on purpose, to check it reaches the admin's Telegram."""
    alerts = alerts_from(Settings())
    alerts.send(TEST_ALERT)
    if isinstance(alerts, TelegramAlerts):
        typer.echo("sent to the admin's Telegram account")
    else:
        typer.echo(
            "only logged: set TELEGRAM_BOT_TOKEN and AVA_ADMIN_TELEGRAM_ID in .env", err=True
        )
        raise typer.Exit(code=1)


@app.command(name="backfill")
def backfill_command(since: DateOption, until: DateOption) -> None:
    """Re-read a fixed range without moving the bookmark."""
    _print_logs(asyncio.run(_run((_utc(since), _utc(until)))))


async def _run(window: tuple[datetime, datetime] | None) -> list[RunLog]:
    settings = Settings()
    source = create_async_engine(settings.require_pipeline_url())
    warehouse = open_warehouse(settings.warehouse_path)
    target = IngestTarget(source=source, warehouse=warehouse, lake_dir=settings.lake_dir)
    try:
        if window is None:
            return await ingest(target)
        return await backfill(target, *window)
    finally:
        warehouse.close()
        await source.dispose()
