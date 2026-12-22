"""The hook-ups (D26): Ava, the bot and the web back end each trace and beat as one service.

ava/telemetry.py and bot/telemetry.py are tested on their own in test_telemetry.py; these
tests check each service actually uses them, under the name the pipeline's watcher expects.
"""

import asyncio
import uuid

import httpx
from aiogram.types import InlineKeyboardMarkup
from fastapi import FastAPI
from opentelemetry.sdk.trace import ReadableSpan
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import SpanKind

from ava.api.app import create_app
from ava.cli import SERVICE_NAME as AVA_SERVICE
from ava.settings import AvaSettings
from ava.telemetry import HEARTBEAT_HEALTHY, HEARTBEAT_SPAN
from ava_client import AvaClient
from bot.app import build_dispatcher
from bot.people import BotContext
from bot.telemetry import SERVICE_NAME as BOT_SERVICE
from bot.telemetry import UpdateTracing
from pipeline.settings import Settings
from tests.conftest import Databases
from tests.support.ava_client import CALLER_KEY, MASTER_KEY
from tests.support.scripted_model import failing_model, services_with
from tests.support.spans import named
from tests.support.web_harness import web_settings
from web.app import AVA_HEALTH_PATH, create_web_app
from web.app import SERVICE_NAME as WEB_SERVICE

FIRST_BEAT_WAIT_SECONDS = 5.0
POLL_SECONDS = 0.02


async def _first_beat(app: FastAPI, spans: InMemorySpanExporter) -> ReadableSpan:
    """Runs the app's start-up until its first heartbeat lands, then shuts it down."""
    async with app.router.lifespan_context(app):
        async with asyncio.timeout(FIRST_BEAT_WAIT_SECONDS):
            while not named(spans, HEARTBEAT_SPAN):
                await asyncio.sleep(POLL_SECONDS)
    [beat] = named(spans, HEARTBEAT_SPAN)
    return beat


def _fake_ava(status_code: int) -> httpx.AsyncClient:
    def answer(request: httpx.Request) -> httpx.Response:
        found = request.url.path == AVA_HEALTH_PATH
        return httpx.Response(status_code if found else 404, json={})

    return httpx.AsyncClient(transport=httpx.MockTransport(answer), base_url="http://ava")


async def _record(_text: str, _buttons: InlineKeyboardMarkup) -> None:
    return None


async def test_ava_beats_while_its_database_answers(
    databases: Databases, spans: InMemorySpanExporter
) -> None:
    settings = AvaSettings(caller_key=CALLER_KEY, master_key=MASTER_KEY)
    app = create_app(settings, databases.app, services_with(failing_model()))
    beat = await _first_beat(app, spans)
    assert beat.attributes is not None and beat.attributes[HEARTBEAT_HEALTHY] is True


async def test_the_web_beats_healthy_while_ava_answers(spans: InMemorySpanExporter) -> None:
    async with _fake_ava(200) as ava:
        beat = await _first_beat(create_web_app(web_settings(), ava, _record), spans)
    assert beat.attributes is not None and beat.attributes[HEARTBEAT_HEALTHY] is True


async def test_the_web_beats_unhealthy_when_ava_fails(spans: InMemorySpanExporter) -> None:
    async with _fake_ava(503) as ava:
        beat = await _first_beat(create_web_app(web_settings(), ava, _record), spans)
    assert beat.attributes is not None and beat.attributes[HEARTBEAT_HEALTHY] is False


async def test_a_web_request_gets_one_span_named_by_its_route(
    spans: InMemorySpanExporter,
) -> None:
    async with _fake_ava(200) as ava:
        web = create_web_app(web_settings(), ava, _record)
        transport = httpx.ASGITransport(app=web)
        async with httpx.AsyncClient(transport=transport, base_url="https://web") as browser:
            response = await browser.get("/api/me")
    [span] = named(spans, "GET /api/me")  # FastAPI's own span is off, so only ours
    assert span.attributes is not None
    assert span.attributes["http.response.status_code"] == response.status_code


async def test_the_bot_traces_every_update() -> None:
    async with httpx.AsyncClient(base_url="http://ava") as http:
        dispatcher = build_dispatcher(BotContext(AvaClient(http, CALLER_KEY), None))
    assert any(isinstance(layer, UpdateTracing) for layer in dispatcher.update.outer_middleware)


def test_the_watcher_watches_every_service_by_its_own_name() -> None:
    # A renamed service would go quiet in the watcher's eyes and page the admin for nothing.
    assert set(Settings().watched_services) == {AVA_SERVICE, BOT_SERVICE, WEB_SERVICE}


async def test_an_ava_request_gets_only_ava_s_own_span(
    databases: Databases, spans: InMemorySpanExporter
) -> None:
    # FastAPI's own span would record the path with the owner's id in it (D26).
    settings = AvaSettings(caller_key=CALLER_KEY, master_key=MASTER_KEY)
    app = create_app(settings, databases.app, services_with(failing_model()))
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://ava"
    ) as ava:
        await ava.delete(f"/v1/deletions/user/{uuid.uuid4()}", headers={"X-Caller-Key": CALLER_KEY})
    server_spans = [span for span in spans.get_finished_spans() if span.kind == SpanKind.SERVER]
    assert [span.name for span in server_spans] == ["DELETE /v1/deletions/{owner_kind}/{owner_id}"]
