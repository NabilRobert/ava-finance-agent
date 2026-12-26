"""The jobs Dagster runs and when (D7): `dagster dev -m pipeline.orchestration.definitions`.

- hourly, at 5 past each hour: ingest, dbt build with its checks, the health check;
- nightly, at 03:00 Jakarta time: the lake rewrite, then the deletion audit;
- a failed run of either, after its retries, sends one alert to the admin;
- every 5 minutes, the watcher reads the traces of `settings.watched_services` (Ava, the
  bot and the web back end by default) and alerts when one goes quiet or starts failing
  (watch.py).

Steps run one at a time in one process (the in-process executor): DuckDB takes one
writer, and the laptop runs one heavy job at a time. ops/dagster/dagster.yaml queues
runs so the hourly and nightly jobs never overlap either.
"""

# Dagster's decorators and selections are only partly typed; the rest of this file is checked.
# pyright: reportUnknownMemberType=false, reportUnknownVariableType=false
# pyright: reportUnknownArgumentType=false

from datetime import UTC, datetime

import dagster as dg
from dagster_dbt import DbtCliResource

from pipeline.orchestration.assets import DBT_PROJECT, build_assets
from pipeline.orchestration.resources import RETRY_POLICY, PipelineResource
from pipeline.orchestration.watch import TraceQuery, alert_changes, find_problems

HOURLY_CRON = "5 * * * *"
NIGHTLY_CRON = "0 3 * * *"
NIGHTLY_TIME_ZONE = "Asia/Jakarta"  # Arthur's night, when nothing else runs
MAX_ERROR_TYPES = 3
SCHEDULES_START = dg.DefaultScheduleStatus.RUNNING
WATCH_SECONDS = 300  # cheap: a few queries; the beats themselves come every 15 minutes

hourly_job = dg.define_asset_job(
    "hourly", selection=dg.AssetSelection.all() - dg.AssetSelection.groups("nightly")
)
nightly_job = dg.define_asset_job("nightly", selection=dg.AssetSelection.groups("nightly"))


def failed_run_alert(job_name: str, steps: list[str], error_types: list[str], run_id: str) -> str:
    """Names and types only: an exception's text can carry a database URL."""
    return (
        f"🔴 Ava pipeline: the {job_name} run failed after its retries.\n"
        f"Failed steps: {', '.join(steps) or 'none recorded'}\n"
        f"Errors: {', '.join(error_types[:MAX_ERROR_TYPES]) or 'unknown'}\n"
        f"Run: {run_id}"
    )


@dg.run_failure_sensor(
    monitored_jobs=[hourly_job, nightly_job], default_status=dg.DefaultSensorStatus.RUNNING
)
def alert_on_failed_run(context: dg.RunFailureSensorContext, pipeline: PipelineResource) -> None:
    failures = context.get_step_failure_events()
    steps = sorted({event.step_key or "?" for event in failures})
    error_types: set[str] = set()
    for event in failures:
        error = event.step_failure_data.error
        while error is not None and error.cause is not None:
            error = error.cause  # past Dagster's wrappers (a retry, a Failure) to the real one
        if error is not None and error.cls_name:
            error_types.add(error.cls_name)
    pipeline.alerts().send(
        failed_run_alert(
            context.dagster_run.job_name, steps, sorted(error_types), context.dagster_run.run_id
        )
    )


@dg.sensor(minimum_interval_seconds=WATCH_SECONDS, default_status=dg.DefaultSensorStatus.RUNNING)
def watch_services(
    context: dg.SensorEvaluationContext, pipeline: PipelineResource
) -> dg.SkipReason:
    """Alerts on a service that went quiet or started failing (watch.py); runs no job."""
    settings = pipeline.settings()
    if not settings.traces_query_url:
        return dg.SkipReason("AVA_TRACES_QUERY_URL is not set: nothing to watch")
    now = datetime.now(UTC)
    problems = find_problems(TraceQuery(settings.traces_query_url), settings.watched_services, now)
    context.update_cursor(alert_changes(pipeline.alerts(), problems, context.cursor, now))
    return dg.SkipReason(f"{len(problems)} open problems")


def resources_for(pipeline: PipelineResource) -> dict[str, PipelineResource | DbtCliResource]:
    return {"pipeline": pipeline, "dbt": DbtCliResource(project_dir=DBT_PROJECT)}


def build_definitions(
    retry_policy: dg.RetryPolicy = RETRY_POLICY, pipeline: PipelineResource | None = None
) -> dg.Definitions:
    """Tests pass a retry policy without waits and a pipeline pointed at their database."""
    return dg.Definitions(
        assets=build_assets(retry_policy),
        jobs=[hourly_job, nightly_job],
        # Running from the start: a fresh DAGSTER_HOME has no schedule state, and a schedule
        # left at Dagster's default (stopped) never runs until someone starts it by hand.
        schedules=[
            dg.ScheduleDefinition(
                job=hourly_job, cron_schedule=HOURLY_CRON, default_status=SCHEDULES_START
            ),
            dg.ScheduleDefinition(
                job=nightly_job,
                cron_schedule=NIGHTLY_CRON,
                execution_timezone=NIGHTLY_TIME_ZONE,
                default_status=SCHEDULES_START,
            ),
        ],
        sensors=[alert_on_failed_run, watch_services],
        resources=resources_for(pipeline or PipelineResource()),
        executor=dg.in_process_executor,
    )


defs = build_definitions()
