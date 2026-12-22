"""Ava's and the bot's traces: a span per request and per update, heartbeats, no content (N4)."""

import asyncio
import contextlib
import uuid
from datetime import UTC, datetime

import httpx
from aiogram import Bot
from aiogram.dispatcher.event.bases import UNHANDLED
from aiogram.types import Chat, Message, TelegramObject, Update, User
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from opentelemetry import trace
from opentelemetry.sdk.trace import ReadableSpan
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from sqlalchemy.ext.asyncio import create_async_engine

from ava.api.app import create_app
from ava.settings import AvaSettings
from ava.telemetry import (
    FASTAPI_OWN_TELEMETRY_OFF,
    HEARTBEAT_HEALTHY,
    HEARTBEAT_SPAN,
    beat_once,
    database_check,
    heartbeat,
    inject_trace_context,
    instrument_app,
)
from bot.telemetry import UPDATE_SPAN, TelegramHeartbeat, UpdateTracing
from tests.conftest import Databases
from tests.support.ava_client import CALLER_KEY, MASTER_KEY
from tests.support.fake_telegram import FAKE_TOKEN, FakeSession
from tests.support.scripted_model import failing_model, services_with
from tests.support.spans import named as named_by_anyone
from tests.support.waiting import wait_until

SECRET_TEXT = "gaji 5jt dari kantor"  # noqa: S105 -- a message no span may carry


def named(spans: InMemorySpanExporter, name: str) -> list[ReadableSpan]:
    """Only Ava's and the bot's own spans: create_app here still has FastAPI's turned on."""
    ours = ("ava", "ava-bot")
    return [
        span
        for span in named_by_anyone(spans, name)
        if span.instrumentation_scope is not None and span.instrumentation_scope.name in ours
    ]


def _values(span: ReadableSpan) -> list[str]:
    """Everything a span carries as text: its name, status, attributes and events."""
    event_values = [str(v) for event in span.events for v in (event.attributes or {}).values()]
    attribute_values = [str(value) for value in (span.attributes or {}).values()]
    return [span.name, str(span.status.description), *attribute_values, *event_values]


def _ava(databases: Databases) -> FastAPI:
    settings = AvaSettings(caller_key=CALLER_KEY, master_key=MASTER_KEY)
    # create_app hooks up its own tracing; adding it here would count every request twice.
    return create_app(settings, databases.app, services_with(failing_model()))


def _client(app: FastAPI) -> httpx.AsyncClient:
    transport = httpx.ASGITransport(app=app)
    return httpx.AsyncClient(
        transport=transport, base_url="http://ava", event_hooks={"request": [inject_trace_context]}
    )


async def test_a_request_span_names_the_route_never_the_ids_in_it(
    databases: Databases, spans: InMemorySpanExporter
) -> None:
    owner_id = str(uuid.uuid4())
    async with _client(_ava(databases)) as client:
        response = await client.delete(
            f"/v1/deletions/user/{owner_id}", headers={"X-Caller-Key": CALLER_KEY}
        )
    [span] = named(spans, "DELETE /v1/deletions/{owner_kind}/{owner_id}")
    assert response.status_code == 404
    assert span.attributes is not None and span.attributes["http.response.status_code"] == 404
    assert "error.type" not in span.attributes  # a refusal, not a failure of the service
    assert all(owner_id not in value for value in _values(span))


async def _failing_app() -> FastAPI:
    app = FastAPI(telemetry=FASTAPI_OWN_TELEMETRY_OFF)

    @app.get("/broken")
    async def broken() -> JSONResponse:  # pyright: ignore[reportUnusedFunction]
        return JSONResponse({"detail": "down"}, status_code=503)

    instrument_app(app)
    return app


async def test_a_server_error_marks_the_span_as_an_error(spans: InMemorySpanExporter) -> None:
    async with _client(await _failing_app()) as client:
        await client.get("/broken")
    [span] = named_by_anyone(spans, "GET /broken")  # FastAPI's own span is off
    assert span.status.status_code == trace.StatusCode.ERROR
    assert span.attributes is not None and span.attributes["error.type"] == "503"


async def test_a_route_that_raises_leaves_its_class_but_never_its_text(
    spans: InMemorySpanExporter,
) -> None:
    app = FastAPI(telemetry=FASTAPI_OWN_TELEMETRY_OFF)

    @app.get("/crash")
    async def crash() -> None:  # pyright: ignore[reportUnusedFunction]
        raise RuntimeError(SECRET_TEXT)

    instrument_app(app)
    async with _client(app) as client:
        with contextlib.suppress(RuntimeError):
            await client.get("/crash")
    [span] = named(spans, "GET /crash")
    assert span.attributes is not None and span.attributes["error.type"] == "RuntimeError"
    assert all(SECRET_TEXT not in value for value in _values(span))


async def test_a_call_from_inside_a_span_continues_its_trace_in_ava(
    databases: Databases, spans: InMemorySpanExporter
) -> None:
    tracer = trace.get_tracer("tests")
    async with _client(_ava(databases)) as client:
        with tracer.start_as_current_span("bot update") as caller:
            await client.delete(f"/v1/deletions/user/{uuid.uuid4()}")
    [server] = named(spans, "DELETE /v1/deletions/{owner_kind}/{owner_id}")
    assert server.parent is not None
    assert server.parent.span_id == caller.get_span_context().span_id


def _update(text: str) -> Update:
    person = User(id=4242, is_bot=False, first_name="Tester")
    message = Message(
        message_id=1,
        date=datetime.now(UTC),
        chat=Chat(id=4242, type="private"),
        from_user=person,
        text=text,
    )
    return Update(update_id=1, message=message)


async def _handled(_event: TelegramObject, _data: dict[str, object]) -> str:
    return "handled"


async def _ignored(_event: TelegramObject, _data: dict[str, object]) -> object:
    return UNHANDLED


async def test_an_update_span_says_its_kind_and_outcome_without_the_text_or_person(
    spans: InMemorySpanExporter,
) -> None:
    await UpdateTracing()(_handled, _update(SECRET_TEXT), {})
    await UpdateTracing()(_ignored, _update("hi"), {})
    handled, ignored = named(spans, UPDATE_SPAN)
    assert handled.attributes == {"ava_bot.update.type": "message", "ava_bot.update.handled": True}
    assert ignored.attributes is not None and ignored.attributes["ava_bot.update.handled"] is False
    assert all(SECRET_TEXT not in value and "4242" not in value for value in _values(handled))


async def test_an_update_that_raises_is_an_error_span(spans: InMemorySpanExporter) -> None:
    async def broken(_event: TelegramObject, _data: dict[str, object]) -> None:
        raise ConnectionError(SECRET_TEXT)

    try:
        await UpdateTracing()(broken, _update("hi"), {})
    except ConnectionError:
        pass
    [span] = named(spans, UPDATE_SPAN)
    assert span.status.status_code == trace.StatusCode.ERROR
    assert span.attributes is not None and span.attributes["error.type"] == "ConnectionError"
    assert all(SECRET_TEXT not in value for value in _values(span))


async def test_a_heartbeat_reports_whether_its_check_passed(spans: InMemorySpanExporter) -> None:
    async def fine() -> None:
        return None

    async def broken() -> None:
        raise TimeoutError

    with trace.get_tracer("tests").start_as_current_span("startup"):
        assert await beat_once(fine) is True
    assert await beat_once(broken) is False
    healthy, unhealthy = named(spans, HEARTBEAT_SPAN)
    assert healthy.attributes is not None and healthy.attributes[HEARTBEAT_HEALTHY] is True
    assert unhealthy.attributes is not None and unhealthy.attributes["error.type"] == "TimeoutError"
    assert healthy.parent is None  # each beat is its own trace


async def test_heartbeats_keep_coming_until_the_service_stops(spans: InMemorySpanExporter) -> None:
    async def fine() -> None:
        return None

    def beats() -> int:
        return len(named(spans, HEARTBEAT_SPAN))

    async with heartbeat(fine, interval_seconds=0.01):
        await wait_until(lambda: beats() >= 3, "three heartbeats")
    stopped_at = beats()
    await asyncio.sleep(0.05)  # a few intervals in which no beat may come
    assert beats() == stopped_at


async def test_avas_heartbeat_checks_its_database(databases: Databases) -> None:
    unreachable = create_async_engine("postgresql+asyncpg://nobody@127.0.0.1:1/none")
    assert await beat_once(database_check(databases.app)) is True
    assert await beat_once(database_check(unreachable)) is False
    await unreachable.dispose()


async def test_the_bots_heartbeat_asks_telegram_while_it_polls(
    spans: InMemorySpanExporter,
) -> None:
    session = FakeSession()
    beats = TelegramHeartbeat()
    await beats.start(Bot(FAKE_TOKEN, session=session))
    await wait_until(lambda: bool(named(spans, HEARTBEAT_SPAN)), "the first heartbeat")
    await beats.stop()
    [beat] = named(spans, HEARTBEAT_SPAN)
    assert beat.attributes is not None and beat.attributes[HEARTBEAT_HEALTHY] is True
    assert [type(method).__name__ for method in session.sent] == ["GetMe"]
