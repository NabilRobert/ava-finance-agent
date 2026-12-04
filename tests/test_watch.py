"""The watcher: a quiet or failing service alerts the admin, through the trace viewer's API."""

import json
from datetime import UTC, datetime, timedelta
from typing import Any

import dagster as dg
import httpx

from ava.telemetry import HEARTBEAT_HEALTHY, HEARTBEAT_SPAN
from pipeline.alerts import REPEAT_INTERVAL
from pipeline.orchestration.definitions import watch_services
from pipeline.orchestration.resources import PipelineResource
from pipeline.orchestration.watch import (
    VIEWER_UNREACHABLE,
    SpanSeen,
    TraceQuery,
    alert_changes,
    find_problems,
    service_problems,
)
from pipeline.settings import Settings

NOW = datetime(2026, 12, 20, 9, tzinfo=UTC)


class RecordedAlerts:
    def __init__(self) -> None:
        self.texts: list[str] = []

    def send(self, text: str) -> None:
        self.texts.append(text)


def _span(name: str, minutes_ago: float, **attributes: Any) -> SpanSeen:
    return SpanSeen("ava", name, NOW - timedelta(minutes=minutes_ago), attributes)


def _beat(minutes_ago: float, healthy: bool = True) -> SpanSeen:
    return _span(HEARTBEAT_SPAN, minutes_ago, **{HEARTBEAT_HEALTHY: healthy})


def _otlp(service: str, spans: list[tuple[str, datetime]]) -> dict[str, Any]:
    """A Jaeger v3 answer holding these spans."""
    return {
        "result": {
            "resourceSpans": [
                {
                    "resource": {
                        "attributes": [{"key": "service.name", "value": {"stringValue": service}}]
                    },
                    "scopeSpans": [
                        {
                            "spans": [
                                {
                                    "name": name,
                                    "startTimeUnixNano": str(int(start.timestamp() * 1e9)),
                                    "attributes": [
                                        {"key": HEARTBEAT_HEALTHY, "value": {"boolValue": True}}
                                    ],
                                }
                                for name, start in spans
                            ]
                        }
                    ],
                }
            ]
        }
    }


def _viewer(answers: dict[str, httpx.Response]) -> TraceQuery:
    def answer(request: httpx.Request) -> httpx.Response:
        return answers[request.url.params["query.service_name"]]

    return TraceQuery("http://viewer", transport=httpx.MockTransport(answer))


def test_a_service_with_a_recent_healthy_beat_and_few_errors_is_fine() -> None:
    spans = [_beat(3), *[_span("POST /v1/questions", 1) for _ in range(20)]]
    assert service_problems("ava", spans, NOW) == {}


def test_a_service_without_a_beat_for_12_minutes_is_down() -> None:
    problems = service_problems("ava-bot", [_beat(13)], NOW)
    assert list(problems) == ["ava-bot down"]


def test_a_service_whose_last_check_failed_is_unhealthy() -> None:
    spans = [
        _beat(8),
        _span(HEARTBEAT_SPAN, 2, **{HEARTBEAT_HEALTHY: False, "error.type": "OSError"}),
    ]
    problems = service_problems("ava", spans, NOW)
    assert list(problems) == ["ava unhealthy"]
    assert "OSError" in problems["ava unhealthy"]


def test_five_failures_in_twenty_is_an_error_spike_but_four_is_not() -> None:
    ok = [_span("POST /v1/questions", 1) for _ in range(15)]
    failed = [_span("POST /v1/questions", 1, **{"error.type": "500"}) for _ in range(5)]
    assert list(service_problems("ava", [_beat(1), *ok, *failed], NOW)) == ["ava errors"]
    assert service_problems("ava", [_beat(1), *ok, *failed[:4]], NOW) == {}


def test_the_viewer_query_reads_only_the_services_own_spans() -> None:
    ours = _otlp("ava", [(HEARTBEAT_SPAN, NOW - timedelta(minutes=2))])
    body = {
        "result": {
            "resourceSpans": [
                *ours["result"]["resourceSpans"],
                *_otlp("ava-bot", [("bot update", NOW)])["result"]["resourceSpans"],
            ]
        }
    }
    query = _viewer({"ava": httpx.Response(200, json=body)})
    [span] = query.spans("ava", NOW - timedelta(minutes=15), NOW)
    assert (span.name, span.attributes[HEARTBEAT_HEALTHY]) == (HEARTBEAT_SPAN, True)


def test_no_traces_at_all_means_the_service_is_down() -> None:
    query = _viewer({"ava": httpx.Response(404), "ava-bot": httpx.Response(404)})
    assert set(find_problems(query, ["ava", "ava-bot"], NOW)) == {"ava down", "ava-bot down"}


def test_an_unreadable_viewer_is_its_own_problem() -> None:
    query = _viewer({"ava": httpx.Response(502)})
    assert list(find_problems(query, ["ava"], NOW)) == [VIEWER_UNREACHABLE]


def test_alerts_go_out_once_repeat_after_four_hours_and_clear_when_solved() -> None:
    alerts, down = RecordedAlerts(), {"ava-bot down": "ava-bot sent no heartbeat"}
    cursor = alert_changes(alerts, down, None, NOW)
    cursor = alert_changes(alerts, down, cursor, NOW + timedelta(minutes=5))
    cursor = alert_changes(alerts, down, cursor, NOW + REPEAT_INTERVAL)
    cursor = alert_changes(alerts, {}, cursor, NOW + REPEAT_INTERVAL + timedelta(minutes=5))
    assert alerts.texts[:2] == ["ava-bot sent no heartbeat", "ava-bot sent no heartbeat"]
    assert alerts.texts[2] == "✅ Ava monitoring: back to normal (ava-bot down)."
    assert json.loads(cursor) == {}


def test_an_unreadable_viewer_clears_nothing() -> None:
    alerts = RecordedAlerts()
    cursor = alert_changes(alerts, {"ava down": "ava is down"}, None, NOW)
    alert_changes(alerts, {VIEWER_UNREACHABLE: "can't read"}, cursor, NOW + timedelta(minutes=5))
    assert alerts.texts == ["ava is down", "can't read"]


class _Unwatched(PipelineResource):
    def settings(self) -> Settings:
        return Settings(_env_file=None)  # pyright: ignore[reportCallIssue]


def test_the_watcher_waits_until_the_viewer_is_set() -> None:
    context = dg.build_sensor_context(resources={"pipeline": _Unwatched()})
    result = watch_services(context)
    assert isinstance(result, dg.SkipReason)
    assert result.skip_message is not None and "AVA_TRACES_QUERY_URL" in result.skip_message
