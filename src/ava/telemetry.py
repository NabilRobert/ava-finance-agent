"""Traces from every Ava service to agent-observability's viewer (D2), and their heartbeats.

- `configure_tracing(service)`: exports spans over OTLP when OTEL_EXPORTER_OTLP_ENDPOINT is
  set (for example http://127.0.0.1:4318). The pipeline, Ava's API, the bot and the web back
  end each call it once at start-up with their own service name.
- `TracingMiddleware`: one SERVER span per HTTP request, named by its route template
  (`POST /v1/questions`), with the method, the route and the status. It continues a trace
  the caller started (the bot sends `traceparent`). A 5xx is an error; a 4xx is a refusal,
  which Ava counts in its metadata, not an error of the service.
- `heartbeat(check)`: a background task that sends one root `heartbeat` span every 15
  minutes, after checking what the service needs (Ava: its database; the bot: Telegram).
  The pipeline's watcher alerts when a service's heartbeats stop (orchestration/watch.py).

Metadata only (N4; agent-observability's rule 5): never a path with ids in it, a query
string, a header, a body, a client address or an exception's text.
"""

import asyncio
import os
from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import asynccontextmanager, suppress
from typing import Any

import httpx
from fastapi import FastAPI
from fastapi.telemetry import TelemetryConfig
from opentelemetry import propagate, trace
from opentelemetry.context import Context
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.trace import Span, SpanKind, Status, StatusCode
from pydantic_ai.capabilities.instrumentation import Instrumentation
from pydantic_ai.models.instrumented import InstrumentationSettings
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

ENDPOINT_ENV = "OTEL_EXPORTER_OTLP_ENDPOINT"
HEARTBEAT_SPAN = "heartbeat"
HEARTBEAT_HEALTHY = "ava.heartbeat.healthy"
# 96 traces a day per service. The viewer keeps 5,000 traces in 256 MB and drops the oldest;
# agent-observability's owner asked for no more often than this (2026-12-04).
HEARTBEAT_SECONDS = 900.0
CHECK_TIMEOUT_SECONDS = 10.0
FIRST_SERVER_ERROR = 500
UNMATCHED_ROUTE = "unmatched"
# Asked every minute or every few seconds by machines, never by a person: the bot's poll
# for due summaries, compose's healthcheck and the uptime probe. Traced, they were most of
# the ~5,000 traces a day the viewer keeps, pushing out real requests. Whether each service
# is up is the heartbeat spans' job.
UNTRACED_PATHS = frozenset({"/v1/daily-summaries/due", "/health", "/api/health", "/api/ready"})

tracer = trace.get_tracer("ava")

# OpenTelemetry records an exception's message as a span event, and as the status text, by
# default. Both are content (agent-observability's rules 3 and 5): a message can quote a
# person's text or carry a database URL. So every span in Ava, the bot and the pipeline is
# started with record_exception=False, set_status_on_exception=False, and sets `error.type`.

# FastAPI (0.165+) traces requests itself once a tracer provider exists, but it records the
# path with its ids, the query string and the server address, and logs exception messages.
# Every Ava app passes this to `FastAPI(telemetry=...)` and uses TracingMiddleware instead,
# which records only what it lists (D26).
FASTAPI_OWN_TELEMETRY_OFF: TelemetryConfig = {
    "tracing": False,
    "metrics": False,
    "logs": False,
    "operation_spans": False,
}

# PydanticAI's own spans for each model call and tool call, in the GenAI conventions the
# viewer reads (model, tokens, tool name), with no prompt, answer or tool arguments (D33).
MODEL_SPANS_WITHOUT_CONTENT = Instrumentation(
    settings=InstrumentationSettings(include_content=False, include_binary_content=False)
)

Check = Callable[[], Awaitable[object]]
ASGIApp = Callable[
    [dict[str, Any], Callable[..., Awaitable[Any]], Callable[..., Awaitable[Any]]], Awaitable[None]
]


def configure_tracing(service_name: str) -> TracerProvider | None:
    """Starts exporting spans if an endpoint is set; returns the provider to shut down."""
    if not os.environ.get(ENDPOINT_ENV):
        return None
    provider = TracerProvider(resource=Resource.create({"service.name": service_name}))
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
    trace.set_tracer_provider(provider)
    return provider


def _route_template(scope: dict[str, Any]) -> str:
    """`/v1/deletions/{owner_kind}/{owner_id}`, never the path with the ids filled in."""
    route = scope.get("route")
    path = getattr(route, "path", None)
    return path if isinstance(path, str) else UNMATCHED_ROUTE


class TracingMiddleware:
    """Pure ASGI, so a streamed answer's span lasts until its last word is sent."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(
        self,
        scope: dict[str, Any],
        receive: Callable[..., Awaitable[Any]],
        send: Callable[..., Awaitable[Any]],
    ) -> None:
        if scope["type"] != "http" or scope["path"] in UNTRACED_PATHS:
            await self.app(scope, receive, send)
            return
        headers = {
            key.decode("latin-1"): value.decode("latin-1") for key, value in scope["headers"]
        }
        method = str(scope["method"])
        statuses: list[int] = []

        async def send_noting_status(message: dict[str, Any]) -> None:
            if message["type"] == "http.response.start":
                statuses.append(int(message["status"]))
            await send(message)

        context = propagate.extract(headers)
        with tracer.start_as_current_span(
            method,
            context=context,
            kind=SpanKind.SERVER,
            record_exception=False,
            set_status_on_exception=False,
        ) as span:
            try:
                await self.app(scope, receive, send_noting_status)
            except Exception as error:
                span.set_attribute("error.type", type(error).__name__)
                span.set_status(Status(StatusCode.ERROR))
                raise
            finally:
                _name_span(span, scope, method, statuses)
            if statuses and statuses[0] >= FIRST_SERVER_ERROR:
                span.set_attribute("error.type", str(statuses[0]))
                span.set_status(Status(StatusCode.ERROR))


def _name_span(span: Span, scope: dict[str, Any], method: str, statuses: list[int]) -> None:
    """Names the span by its route template once routing has run, and notes the status."""
    route = _route_template(scope)
    span.update_name(f"{method} {route}")
    span.set_attributes({"http.request.method": method, "http.route": route})
    if statuses:
        span.set_attribute("http.response.status_code", statuses[0])


async def inject_trace_context(request: httpx.Request) -> None:
    """An httpx request hook for the bot's and the web's clients to Ava: one trace across both."""
    propagate.inject(request.headers)


def instrument_app(app: FastAPI) -> None:
    """Hook-up for Ava's API and the web back end, in their `create_app`, with
    `FastAPI(..., telemetry=FASTAPI_OWN_TELEMETRY_OFF)`."""
    app.add_middleware(TracingMiddleware)


async def beat_once(check: Check) -> bool:
    """One root `heartbeat` span, healthy if the check passed in time."""
    with tracer.start_as_current_span(
        HEARTBEAT_SPAN, context=Context(), record_exception=False, set_status_on_exception=False
    ) as span:
        try:
            await asyncio.wait_for(check(), CHECK_TIMEOUT_SECONDS)
        except Exception as error:
            span.set_attribute("error.type", type(error).__name__)
            span.set_attribute(HEARTBEAT_HEALTHY, False)
            return False
        span.set_attribute(HEARTBEAT_HEALTHY, True)
        return True


async def _beat_forever(check: Check, interval_seconds: float) -> None:
    while True:
        await beat_once(check)
        await asyncio.sleep(interval_seconds)


@asynccontextmanager
async def heartbeat(
    check: Check, interval_seconds: float = HEARTBEAT_SECONDS
) -> AsyncGenerator[None]:
    """Beats in the background while the block runs (a FastAPI lifespan, the bot's polling)."""
    task = asyncio.create_task(_beat_forever(check, interval_seconds))
    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


def database_check(engine: AsyncEngine) -> Check:
    """Ava is healthy if its database answers."""

    async def check() -> None:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))

    return check
