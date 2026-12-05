"""The hourly health check's failure-rate spike, and what a failed-run alert says."""

from datetime import UTC, datetime, timedelta

import duckdb

from pipeline.orchestration.definitions import failed_run_alert
from pipeline.orchestration.health import failure_rate_spike

NOW = datetime(2026, 12, 20, 9, tzinfo=UTC)


def test_a_failed_run_alert_names_the_steps_and_error_types_only() -> None:
    text = failed_run_alert("hourly", ["ava_raw_tables"], ["ConnectionRefusedError"], "run-1")
    assert "hourly run failed" in text
    assert "ava_raw_tables" in text and "ConnectionRefusedError" in text and "run-1" in text


def _fct_requests(hours: list[tuple[datetime, int, int]]) -> duckdb.DuckDBPyConnection:
    """A warehouse whose fct_requests has, per hour, this many failed and succeeded requests."""
    warehouse = duckdb.connect()
    warehouse.execute("CREATE TABLE fct_requests (hour TIMESTAMPTZ, status VARCHAR)")
    for hour, failed, succeeded in hours:
        rows = [(hour, "failed")] * failed + [(hour, "succeeded")] * succeeded + [(hour, "refused")]
        warehouse.executemany("INSERT INTO fct_requests VALUES (?, ?)", rows)
    return warehouse


def _normal_week(failed_per_hour: int = 1) -> list[tuple[datetime, int, int]]:
    return [(NOW - timedelta(hours=hours), failed_per_hour, 19) for hours in range(1, 24 * 7)]


def test_a_newest_hour_failing_at_twice_the_normal_rate_alerts() -> None:
    spike = failure_rate_spike(_fct_requests([*_normal_week(), (NOW, 4, 16)]))
    assert spike is not None
    assert "4 of 20" in spike.text


def test_a_newest_hour_at_the_normal_rate_does_not_alert() -> None:
    assert failure_rate_spike(_fct_requests([*_normal_week(), (NOW, 1, 19)])) is None


def test_a_quiet_hour_is_too_few_requests_to_judge() -> None:
    assert failure_rate_spike(_fct_requests([*_normal_week(), (NOW, 3, 2)])) is None


def test_an_empty_warehouse_has_no_spike() -> None:
    assert failure_rate_spike(_fct_requests([])) is None
