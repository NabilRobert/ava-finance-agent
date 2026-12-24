"""The Dagster jobs (D7): hourly and nightly runs, retries, and alerts that reach only the admin."""

# DagsterInstance.ephemeral is only partly typed.
# pyright: reportUnknownMemberType=false

import asyncio
from collections.abc import Awaitable, Callable, Iterator
from pathlib import Path

import dagster as dg
import duckdb
import pytest
from aiogram.methods import SendMessage

from ava.metadata.writer import record_requests
from pipeline.alerts import Alerts, TelegramAlerts
from pipeline.ingest.run import IngestTarget, RunLog
from pipeline.ingest.warehouse import WAREHOUSE_CONFIG
from pipeline.orchestration import assets
from pipeline.orchestration.definitions import alert_on_failed_run, build_definitions, resources_for
from pipeline.orchestration.resources import PipelineResource
from pipeline.settings import Settings
from world.generate import generate_world

from ..conftest import Databases
from ..support.factories import request
from ..support.fake_telegram import FAKE_TOKEN, FakeSession
from ..support.worlds import small_world

pytestmark = pytest.mark.usefixtures("away_from_the_checkout")  # dbt loads a .env (bug 123)

ADMIN_ID = 777
NO_WAIT = dg.RetryPolicy(max_retries=3, delay=0)
SECRET = "hunter2"  # noqa: S105 -- stands in for a password inside a connection error


class PipelineForTests(PipelineResource):
    """Points at the test's database, warehouse and lake; alerts go to a fake Telegram."""

    pipeline_database_url: str
    warehouse_path: str
    lake_dir: str

    def settings(self) -> Settings:
        return Settings(
            _env_file=None,  # pyright: ignore[reportCallIssue]
            pipeline_database_url=self.pipeline_database_url,
            warehouse_path=Path(self.warehouse_path),
            lake_dir=Path(self.lake_dir),
        )

    def alerts(self) -> Alerts:
        return TelegramAlerts(FAKE_TOKEN, ADMIN_ID, session=TELEGRAM)


TELEGRAM = FakeSession()


@pytest.fixture(autouse=True)
def fresh_telegram() -> Iterator[None]:
    TELEGRAM.sent.clear()
    yield


@pytest.fixture
def pipeline(databases: Databases, warehouse_path: Path, tmp_path: Path) -> PipelineForTests:
    url = databases.pipeline.url.render_as_string(hide_password=False)
    return PipelineForTests(
        pipeline_database_url=url,
        warehouse_path=str(warehouse_path),
        lake_dir=str(tmp_path / "lake"),
    )


async def _run(
    pipeline: PipelineForTests, job_name: str, instance: dg.DagsterInstance | None = None
) -> dg.ExecuteInProcessResult:
    """In a thread, as Dagster runs a step: the steps start their own event loops."""
    definitions = build_definitions(retry_policy=NO_WAIT, pipeline=pipeline)
    job = definitions.resolve_job_def(job_name)
    return await asyncio.to_thread(
        job.execute_in_process,
        instance=instance or dg.DagsterInstance.ephemeral(),
        raise_on_error=False,
    )


def _alerts_sent() -> list[tuple[int, str]]:
    return [
        (method.chat_id, method.text)
        for method in TELEGRAM.sent
        if isinstance(method, SendMessage) and isinstance(method.chat_id, int)
    ]


def _query(warehouse_path: Path, sql: str) -> list[tuple[object, ...]]:
    with duckdb.connect(str(warehouse_path), config=WAREHOUSE_CONFIG) as connection:
        return connection.execute(sql).fetchall()


async def test_the_hourly_job_ingests_and_builds_without_alerting_on_a_quiet_source(
    databases: Databases, pipeline: PipelineForTests
) -> None:
    # December 1st's world is days old by now: a quiet night looks the same to this job.
    await generate_world(databases.app, small_world())
    result = await _run(pipeline, "hourly")
    assert result.success
    assert _query(Path(pipeline.warehouse_path), "SELECT count(*) > 0 FROM fct_requests") == [
        (True,)
    ]
    assert not any("hours old" in text for _, text in _alerts_sent())


async def test_a_failed_block_check_fails_the_run_without_a_retry(
    databases: Databases, pipeline: PipelineForTests
) -> None:
    async with databases.app.begin() as connection:
        await record_requests(connection, [request()])
    assert (await _run(pipeline, "hourly")).success
    with duckdb.connect(pipeline.warehouse_path, config=WAREHOUSE_CONFIG) as warehouse:
        warehouse.execute(  # a row in a shape this warehouse doesn't know
            "INSERT INTO raw_requests SELECT * REPLACE (gen_random_uuid()::varchar AS request_id, "
            "99 AS schema_version) FROM raw_requests LIMIT 1"
        )
    result = await _run(pipeline, "hourly")
    assert not result.success
    retried = [event for event in result.all_events if event.is_step_up_for_retry]
    assert retried == []


def _failing_once(error: Exception) -> Callable[[IngestTarget], Awaitable[list[RunLog]]]:
    real_ingest = assets.ingest
    calls: list[int] = []

    async def ingest_or_fail(target: IngestTarget) -> list[RunLog]:
        calls.append(1)
        if len(calls) == 1:
            raise error
        return await real_ingest(target)

    return ingest_or_fail


async def _materialize_ingest(pipeline: PipelineForTests) -> dg.ExecuteInProcessResult:
    return await asyncio.to_thread(
        dg.materialize,
        assets.build_assets(NO_WAIT),
        selection=list(assets.RAW_TABLE_KEYS.values()),
        resources=resources_for(pipeline),
        instance=dg.DagsterInstance.ephemeral(),
        raise_on_error=False,
    )


async def test_a_lost_connection_is_retried_and_the_run_succeeds(
    databases: Databases, pipeline: PipelineForTests, monkeypatch: pytest.MonkeyPatch
) -> None:
    await generate_world(databases.app, small_world())
    monkeypatch.setattr(assets, "ingest", _failing_once(ConnectionResetError("reset")))
    result = await _materialize_ingest(pipeline)
    assert result.success
    assert sum(event.is_step_up_for_retry for event in result.all_events) == 1


async def test_bad_data_in_the_ingest_is_not_retried(
    databases: Databases, pipeline: PipelineForTests, monkeypatch: pytest.MonkeyPatch
) -> None:
    await generate_world(databases.app, small_world())
    monkeypatch.setattr(assets, "ingest", _failing_once(ValueError("a row of the wrong shape")))
    result = await _materialize_ingest(pipeline)
    assert not result.success
    assert not any(event.is_step_up_for_retry for event in result.all_events)


def _fire_failure_sensor(
    pipeline: PipelineForTests, result: dg.ExecuteInProcessResult, instance: dg.DagsterInstance
) -> None:
    failure = next(event for event in result.all_events if event.is_run_failure)
    context = dg.build_run_status_sensor_context(
        sensor_name="alert_on_failed_run",
        dagster_event=failure,
        dagster_instance=instance,
        dagster_run=result.dagster_run,
    ).for_run_failure()
    alert_on_failed_run(context, pipeline=pipeline)


async def test_a_failed_run_alerts_the_admin_without_the_errors_text(
    pipeline: PipelineForTests, monkeypatch: pytest.MonkeyPatch
) -> None:
    def always_fail(_target: IngestTarget) -> list[RunLog]:
        raise ConnectionRefusedError(f"postgresql://ava:{SECRET}@db/ava refused")

    monkeypatch.setattr(assets, "ingest", always_fail)
    instance = dg.DagsterInstance.ephemeral()
    result = await _run(pipeline, "hourly", instance)
    await asyncio.to_thread(_fire_failure_sensor, pipeline, result, instance)
    [(chat, text)] = _alerts_sent()
    assert chat == ADMIN_ID
    assert "hourly run failed" in text and "ConnectionRefusedError" in text
    assert SECRET not in text


async def test_the_nightly_job_passes_its_audit_on_a_clean_lake(
    databases: Databases, pipeline: PipelineForTests
) -> None:
    await generate_world(databases.app, small_world())
    assert (await _run(pipeline, "hourly")).success
    assert (await _run(pipeline, "nightly")).success


async def test_a_row_left_for_a_deleted_owner_fails_the_nightly_audit(
    databases: Databases, pipeline: PipelineForTests
) -> None:
    await generate_world(databases.app, small_world())
    assert (await _run(pipeline, "hourly")).success
    with duckdb.connect(pipeline.warehouse_path, config=WAREHOUSE_CONFIG) as warehouse:
        warehouse.execute(
            "INSERT INTO raw_deletions (deletion_id, owner_kind, owner_id) "
            "SELECT 'planted', 'user', user_id FROM raw_requests "
            "WHERE business_id IS NULL LIMIT 1"
        )
    result = await _run(pipeline, "nightly")
    assert not result.success
    failure = next(event for event in result.all_events if event.is_step_failure)
    assert "warehouse raw_requests" in str(failure.step_failure_data.error)


def test_every_schedule_and_sensor_runs_on_a_fresh_deploy() -> None:
    """A new DAGSTER_HOME holds no on/off state, so each one's default decides: a schedule
    left stopped sat idle on the server for a day until it was started by hand."""
    definitions = build_definitions()
    repository = definitions.get_repository_def()
    instigators = [*repository.schedule_defs, *repository.sensor_defs]
    names = {instigator.name for instigator in instigators}
    assert {"hourly_schedule", "nightly_schedule"} <= names
    stopped = [one.name for one in instigators if one.default_status.value != "RUNNING"]
    assert stopped == []
