"""Watches Ava's long-running services through agent-observability's viewer (D2, slice 6).

Every 5 minutes a Dagster sensor reads the last 45 minutes of each watched service's spans
from the viewer's query API (Jaeger v3) and alerts the admin when:
- a service sent no heartbeat for 45 minutes (three missed 15-minute beats): it is down;
- its newest heartbeat failed its check (Ava: the database; the bot: Telegram);
- in the last 15 minutes, 5 or more of its requests failed, and at least 1 in 5: an error
  spike. Only request spans count (an HTTP request, a bot update); Ava's step and model
  spans inside them (D33) would otherwise dilute the share and add quality failures, such
  as an ungrounded answer, that aren't outages.
When every watched service is silent at once, the viewer itself has most likely restarted
(it keeps traces in memory), so that is one viewer alert, not an outage per service.
A problem that clears gets a "back to normal" message. The sensor's cursor remembers what
was sent, and repeats an open problem every 4 hours, as alerts.py does for the jobs.

The query and the OTLP JSON parsing are adapted from agent-observability
(replay/common.py: query_traces, parse_otlp_json, at 64c82a6), on httpx instead of urllib.
"""

import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import NotRequired, TypedDict

import httpx

from ava.telemetry import HEARTBEAT_HEALTHY, HEARTBEAT_SPAN
from pipeline.alerts import REPEAT_INTERVAL, Alerts

# agent-observability's owner (2026-12-04): beats every 15 minutes, "down" after three
# missed, so one late export doesn't page anyone. Faster detection is Arthur's call.
HEARTBEAT_GRACE = timedelta(minutes=45)
ERROR_WINDOW = timedelta(minutes=15)
SECONDS_PER_MINUTE = 60
# The windows as the alerts say them ("45 minutes"), so a message never disagrees with them.
GRACE_TEXT = f"{int(HEARTBEAT_GRACE.total_seconds()) // SECONDS_PER_MINUTE} minutes"
ERROR_WINDOW_TEXT = f"{int(ERROR_WINDOW.total_seconds()) // SECONDS_PER_MINUTE} minutes"
# What marks a span as one request: TracingMiddleware's method (Ava, the web) or the bot's
# update type (bot/telemetry.py).
REQUEST_ATTRIBUTES = ("http.request.method", "ava_bot.update.type")
MIN_ERRORS = 5
MIN_ERROR_SHARE = 0.2
SEARCH_DEPTH = 1000  # traces per query; a 15-minute window holds far fewer
QUERY_TIMEOUT_SECONDS = 10.0
NANOSECONDS_PER_SECOND = 1_000_000_000
VIEWER_UNREACHABLE = "viewer unreachable"
VIEWER_SILENT = "viewer silent"
MIN_SERVICES_FOR_A_VIEWER_PROBLEM = 2  # one silent service is that service's problem
NOT_FOUND = 404


class ServiceProblem(StrEnum):
    """What can be wrong with one service; its alert's key is `<service> <problem>`."""

    DOWN = "down"
    UNHEALTHY = "unhealthy"
    ERRORS = "errors"


def problem_key(service: str, problem: ServiceProblem) -> str:
    """The key an alert is kept under in the sensor's cursor (`ava down`)."""
    return f"{service} {problem}"


class OtlpAnyValue(TypedDict, total=False):
    """One attribute's value in OTLP JSON: exactly one of these is set."""

    intValue: str  # OTLP JSON carries 64-bit integers as strings
    doubleValue: float
    stringValue: str
    boolValue: bool


class OtlpKeyValue(TypedDict):
    """One attribute of a span or a resource."""

    key: str
    value: OtlpAnyValue


class OtlpSpan(TypedDict):
    """One span, with only the fields the watcher reads."""

    name: str
    startTimeUnixNano: str  # nanoseconds since 1970, as a string like intValue
    attributes: NotRequired[list[OtlpKeyValue]]


class OtlpScopeSpans(TypedDict):
    """The spans one instrumentation scope (a tracer) sent."""

    spans: list[OtlpSpan]


class OtlpResource(TypedDict, total=False):
    """The service that sent the spans, as attributes (`service.name`)."""

    attributes: list[OtlpKeyValue]


class OtlpResourceSpans(TypedDict):
    """The spans one service sent."""

    resource: NotRequired[OtlpResource]
    scopeSpans: list[OtlpScopeSpans]


class OtlpResult(TypedDict):
    """The traces the query found."""

    resourceSpans: list[OtlpResourceSpans]


class OtlpTraces(TypedDict):
    """The viewer's answer to a trace query (Jaeger v3, OTLP JSON)."""

    result: OtlpResult


# An attribute's plain value; a kind the watcher doesn't read (an array, a map) stays as sent.
type AttributeValue = int | float | str | bool | OtlpAnyValue


@dataclass(frozen=True)
class SpanSeen:
    """One span read back from the viewer."""

    service: str
    name: str
    start: datetime
    attributes: dict[str, AttributeValue]


def _otlp_value(value: OtlpAnyValue) -> AttributeValue:
    if "intValue" in value:
        return int(value["intValue"])
    if "doubleValue" in value:
        return value["doubleValue"]
    if "stringValue" in value:
        return value["stringValue"]
    if "boolValue" in value:
        return value["boolValue"]
    return value


def _attributes_of(pairs: list[OtlpKeyValue]) -> dict[str, AttributeValue]:
    return {pair["key"]: _otlp_value(pair["value"]) for pair in pairs}


def parse_otlp_json(body: OtlpTraces) -> list[SpanSeen]:
    """The spans in a Jaeger v3 trace response."""
    spans: list[SpanSeen] = []
    for resource_spans in body["result"]["resourceSpans"]:
        resource = _attributes_of(resource_spans.get("resource", {}).get("attributes", []))
        service = str(resource.get("service.name", ""))
        for scope_spans in resource_spans["scopeSpans"]:
            for span in scope_spans["spans"]:
                started = int(span["startTimeUnixNano"]) / NANOSECONDS_PER_SECOND
                attributes = _attributes_of(span.get("attributes", []))
                spans.append(
                    SpanSeen(
                        service, span["name"], datetime.fromtimestamp(started, UTC), attributes
                    )
                )
    return spans


class TraceQuery:
    """The viewer's query API; a test passes an httpx transport that answers like it."""

    def __init__(self, base_url: str, transport: httpx.BaseTransport | None = None) -> None:
        self._client = httpx.Client(
            base_url=base_url, timeout=QUERY_TIMEOUT_SECONDS, transport=transport
        )

    def spans(self, service: str, since: datetime, until: datetime) -> list[SpanSeen]:
        """The service's own spans that started in the window."""
        params = {
            "query.service_name": service,
            "query.start_time_min": since.isoformat().replace("+00:00", "Z"),
            "query.start_time_max": until.isoformat().replace("+00:00", "Z"),
            "query.search_depth": str(SEARCH_DEPTH),
        }
        response = self._client.get("/api/v3/traces", params=params)
        if response.status_code == NOT_FOUND:  # the viewer's answer for "no traces"
            return []
        response.raise_for_status()
        return [span for span in parse_otlp_json(response.json()) if span.service == service]


def _is_request(span: SpanSeen) -> bool:
    return any(name in span.attributes for name in REQUEST_ATTRIBUTES)


def service_problems(service: str, spans: list[SpanSeen], now: datetime) -> dict[str, str]:
    """Problem key -> alert text, for one service's last 45 minutes of spans."""
    beats = sorted(
        (
            span
            for span in spans
            if span.name == HEARTBEAT_SPAN and span.start >= now - HEARTBEAT_GRACE
        ),
        key=lambda span: span.start,
    )
    problems: dict[str, str] = {}
    if not beats:
        problems[problem_key(service, ServiceProblem.DOWN)] = (
            f"🔴 Ava monitoring: {service} sent no heartbeat in {GRACE_TEXT}."
        )
    elif beats[-1].attributes.get(HEARTBEAT_HEALTHY) is False:
        failed = beats[-1].attributes.get("error.type", "unknown")
        problems[problem_key(service, ServiceProblem.UNHEALTHY)] = (
            f"🔴 Ava monitoring: {service} is running but its last check failed ({failed})."
        )
    work = [span for span in spans if _is_request(span) and span.start >= now - ERROR_WINDOW]
    errors = [span for span in work if "error.type" in span.attributes]
    if len(errors) >= MIN_ERRORS and len(errors) >= MIN_ERROR_SHARE * len(work):
        problems[problem_key(service, ServiceProblem.ERRORS)] = (
            f"🔴 Ava monitoring: {len(errors)} of {len(work)} {service} requests failed in the "
            f"last {ERROR_WINDOW_TEXT}."
        )
    return problems


def find_problems(query: TraceQuery, services: list[str], now: datetime) -> dict[str, str]:
    problems: dict[str, str] = {}
    for service in services:
        try:
            spans = query.spans(service, now - HEARTBEAT_GRACE, now)
        except httpx.HTTPError as error:
            text = f"🟡 Ava monitoring: the trace viewer can't be read ({type(error).__name__})."
            return {VIEWER_UNREACHABLE: text}
        problems.update(service_problems(service, spans, now))
    return _all_silent_is_the_viewer(problems, services)


def _all_silent_is_the_viewer(problems: dict[str, str], services: list[str]) -> dict[str, str]:
    """Several services silent at once: the viewer restarted, or nothing reaches it."""
    down = [problem_key(service, ServiceProblem.DOWN) for service in services]
    is_every_service_down = all(key in problems for key in down)
    if len(services) < MIN_SERVICES_FOR_A_VIEWER_PROBLEM or not is_every_service_down:
        return problems
    rest = {key: text for key, text in problems.items() if key not in down}
    text = (
        f"🟡 Ava monitoring: no service sent a heartbeat in {GRACE_TEXT}. The trace viewer has "
        "probably restarted (it keeps traces in memory), or the traces aren't reaching it."
    )
    return {**rest, VIEWER_SILENT: text}


def alert_changes(
    alerts: Alerts, problems: dict[str, str], cursor: str | None, now: datetime
) -> str:
    """Sends new problems, repeats due ones and clears solved ones; returns the new cursor."""
    sent: dict[str, str] = json.loads(cursor) if cursor else {}
    for key, text in problems.items():
        last = sent.get(key)
        if last is None or now - datetime.fromisoformat(last) >= REPEAT_INTERVAL:
            alerts.send(text)
            sent[key] = now.isoformat()
    # With the viewer unreadable or empty, nothing is known to be solved: keep what was open.
    is_blind = VIEWER_UNREACHABLE in problems or VIEWER_SILENT in problems
    solved: set[str] = set() if is_blind else set(sent) - set(problems)
    for key in sorted(solved):
        alerts.send(f"✅ Ava monitoring: back to normal ({key}).")
        del sent[key]
    return json.dumps(sent, sort_keys=True)
