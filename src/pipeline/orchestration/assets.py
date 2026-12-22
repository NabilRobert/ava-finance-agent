"""The pipeline's steps as Dagster assets (D7), built by `build_assets` so tests can pick
a retry policy without waits.

Hourly: the ingest fills the raw tables (`ava/raw_*`, the dbt sources' asset keys, so
lineage runs from Ava's tables to every mart); dagster-dbt runs `dbt build`, where each
model is an asset and each dbt test an asset check, and a failed block check fails the
step, never retried; then the health check alerts on a failure-rate spike.
Nightly: the lake rewrite (compaction and deletions), then the deletion audit, which
fails the run if any row is left for a deleted owner.
"""

# dagster-dbt's event stream is only partly typed; the rest of this file is checked.
# pyright: reportUnknownMemberType=false

# Library exception (Any), in the assets' return annotations only: Dagster reads them at run
# time to pick each output's dagster type, where Any means "no type check". A result without a
# value is MaterializeResult[type[NoValueSentinel]], a private class, and the parameter is
# invariant, so nothing public fits; an alias (`type X = …`) isn't understood at run time.

import asyncio
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import dagster as dg
from dagster_dbt import DbtCliResource, DbtProject, dbt_assets
from pydantic import BaseModel

from ava.database.engines import make_engine
from pipeline.alerts import AlertLog
from pipeline.ingest.audit import count_leftovers
from pipeline.ingest.compaction import rewrite_lake
from pipeline.ingest.run import IngestTarget, RunLog, ingest
from pipeline.ingest.sources import INGEST_ORDER, raw_table_name
from pipeline.orchestration.health import (
    Problem,
    failure_rate_spike,
    warn_check_problem,
)
from pipeline.orchestration.resources import (
    PipelineResource,
    retrying_only_self_healing,
    warehouse_path_for_dbt,
)
from pipeline.settings import Settings
from pipeline.transform import TRANSFORM_DIR, run_dbt

DBT_PROJECT = DbtProject(project_dir=TRANSFORM_DIR, profiles_dir=TRANSFORM_DIR)
DBT_SOURCE = "ava"  # transform/models/staging/sources.yml
RAW_TABLE_KEYS = {
    table.name: dg.AssetKey([DBT_SOURCE, raw_table_name(table)]) for table in INGEST_ORDER
}
NEWEST_MART = dg.AssetKey("fct_requests")  # the health check reads it
WARN = "warn"  # a dbt test's status when it failed at severity warn


class DbtTestResult(BaseModel):
    """One node's result in dbt's run_results.json, with only the fields read here."""

    unique_id: str
    status: str  # "pass", "warn", "error", "success", …


class DbtRunResults(BaseModel):
    """dbt's run_results.json artifact, read straight into this from dagster-dbt's dict."""

    results: list[DbtTestResult]


# What dbt's manifest is made from: an edit to any of these leaves it stale.
DBT_SOURCES = ("dbt_project.yml", "models", "macros", "tests", "seeds")


def manifest_is_stale(manifest: Path, project_dir: Path) -> bool:
    """True if the manifest is missing or older than any file it is made from."""
    if not manifest.exists():
        return True
    built_at = manifest.stat().st_mtime
    for name in DBT_SOURCES:
        source = project_dir / name
        files = source.rglob("*") if source.is_dir() else [source]
        if any(path.is_file() and path.stat().st_mtime > built_at for path in files):
            return True
    return False


def _ensure_dbt_manifest() -> None:
    """dagster-dbt reads the models from dbt's manifest, which `dbt parse` writes. A new
    container or a fresh clone has none; a laptop where a model was just edited has an
    old one, which names tests that no longer exist and misses new ones. Either way
    `dbt parse` writes it again here, in a few seconds."""
    if not manifest_is_stale(DBT_PROJECT.manifest_path, TRANSFORM_DIR):
        return
    if not run_dbt(Settings().warehouse_path, "parse"):
        raise RuntimeError("dbt parse failed: run `uv run dbt parse` in transform/ to see why")


_ensure_dbt_manifest()


async def _ingest(pipeline: PipelineResource) -> list[RunLog]:
    settings = pipeline.settings()
    source = make_engine(settings.require_pipeline_url())
    try:
        with pipeline.warehouse() as warehouse:
            return await ingest(IngestTarget(source, warehouse, settings.lake_dir))
    finally:
        await source.dispose()


def _raw_tables_asset(retry_policy: dg.RetryPolicy) -> dg.AssetsDefinition:
    specs = [dg.AssetSpec(key, group_name="ingest") for key in RAW_TABLE_KEYS.values()]

    @dg.multi_asset(specs=specs, retry_policy=retry_policy)
    def ava_raw_tables(pipeline: PipelineResource) -> Iterator[dg.MaterializeResult[Any]]:
        """One incremental ingest: every metadata table from its bookmark (phase 4, section 3)."""
        logs = retrying_only_self_healing(lambda: asyncio.run(_ingest(pipeline)))
        for log in logs:
            yield dg.MaterializeResult(
                asset_key=RAW_TABLE_KEYS[log.table_name],
                metadata={"rows_read": log.rows_read, "rows_deleted": log.rows_deleted},
            )

    return ava_raw_tables


def _warned_tests(run_results: object) -> list[str]:
    results = DbtRunResults.model_validate(run_results).results
    return [result.unique_id for result in results if result.status == WARN]


# The unit tests (transform/models/unit_tests.yml) check the models' logic on fixed rows, so
# they don't change from hour to hour, and they took the build from 2 s to 6 s (measured
# 2026-12-07). CI and the tests run them through build_marts; the hourly run doesn't.
HOURLY_SKIPS = ("--exclude-resource-type", "unit_test")


@dbt_assets(manifest=DBT_PROJECT.manifest_path, project=DBT_PROJECT)
def ava_dbt_models(
    context: dg.AssetExecutionContext, dbt: DbtCliResource, pipeline: PipelineResource
) -> Iterator[Any]:
    """`dbt build`: models with their checks; a block check failing stops what depends on it."""
    with warehouse_path_for_dbt(pipeline.settings().warehouse_path):
        invocation = dbt.cli(["build", *HOURLY_SKIPS], context=context)
        yield from invocation.stream()
    warned = _warned_tests(invocation.get_artifact("run_results.json"))
    if warned:
        _alert(pipeline, [warn_check_problem(warned)])


def _alert(pipeline: PipelineResource, problems: list[Problem]) -> int:
    """Sends each problem's alert unless it was sent recently; returns how many went out."""
    alerts, now = pipeline.alerts(), datetime.now(UTC)
    with pipeline.warehouse() as warehouse:
        log = AlertLog(warehouse)
        return sum(log.send_unless_recent(alerts, p.key, p.text, now) for p in problems)


@dg.asset(deps=[NEWEST_MART], group_name="checks")
def pipeline_health(pipeline: PipelineResource) -> dg.MaterializeResult[Any]:
    """Alerts on a failure-rate spike, and carries on.

    Not on a quiet source: with few users, hours without a request are normal at night,
    and an hourly alert would wake the admin for nothing. Whether Ava is up is the
    heartbeats' job (watch.py). Arthur, 2026-12-05; D26 addendum.
    """
    problems: list[Problem] = []
    with pipeline.warehouse() as warehouse:
        spike = failure_rate_spike(warehouse)
    if spike is not None:
        problems.append(spike)
    sent = _alert(pipeline, problems)
    return dg.MaterializeResult(metadata={"problems": len(problems), "alerts_sent": sent})


def _lake_rewrite_asset(retry_policy: dg.RetryPolicy) -> dg.AssetsDefinition:
    @dg.asset(group_name="nightly", retry_policy=retry_policy)
    def lake_rewrite(pipeline: PipelineResource) -> dg.MaterializeResult[Any]:
        """Each closed day of the lake as one file, without deleted owners' rows."""

        def rewrite() -> dg.MaterializeResult[Any]:
            with pipeline.warehouse() as warehouse:
                lake_dir, today = pipeline.settings().lake_dir, datetime.now(UTC).date()
                summary = rewrite_lake(warehouse, lake_dir, today)
            return dg.MaterializeResult(
                metadata={"folders": summary.folders_rewritten, "files": summary.files_removed}
            )

        return retrying_only_self_healing(rewrite)

    return lake_rewrite


@dg.asset(deps=["lake_rewrite"], group_name="nightly")
def deletion_audit(pipeline: PipelineResource) -> dg.MaterializeResult[Any]:
    """Rows left anywhere for a deleted owner: any count above 0 fails the run (N8)."""
    with pipeline.warehouse() as warehouse:
        counts = count_leftovers(warehouse, pipeline.settings().lake_dir, datetime.now(UTC).date())
    left = {place: count for place, count in counts.items() if count > 0}
    if left:
        places = ", ".join(f"{place}: {count}" for place, count in sorted(left.items()))
        raise dg.Failure(description=f"rows left for deleted owners: {places}", allow_retries=False)
    return dg.MaterializeResult(metadata={"places_checked": len(counts)})


def build_assets(retry_policy: dg.RetryPolicy) -> list[dg.AssetsDefinition]:
    return [
        _raw_tables_asset(retry_policy),
        ava_dbt_models,
        pipeline_health,
        _lake_rewrite_asset(retry_policy),
        deletion_audit,
    ]
