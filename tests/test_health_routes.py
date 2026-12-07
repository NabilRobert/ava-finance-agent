"""The health routes: Ava's GET /health for compose's healthcheck and the web's heartbeat,
the web's GET /api/health for the uptime probe, and neither (nor the bot's due-summary
poll) leaving a trace."""

import httpx
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import SpanKind
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from ava.api import create_app
from ava.settings import AvaSettings
from tests.ava_client import CALLER_KEY, MASTER_KEY
from tests.conftest import Databases
from tests.scripted_model import failing_model, services_with
from tests.web_harness import web_settings
from web.app import create_web_app

# Nothing listens on port 1, so connecting fails at once.
UNREACHABLE_DATABASE = "postgresql+asyncpg://nobody@127.0.0.1:1/none"


def _ava(engine: AsyncEngine) -> httpx.AsyncClient:
    settings = AvaSettings(caller_key=CALLER_KEY, master_key=MASTER_KEY)
    app = create_app(settings, engine, services_with(failing_model()))
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://ava")


def _server_spans(spans: InMemorySpanExporter) -> list[str]:
    return [span.name for span in spans.get_finished_spans() if span.kind == SpanKind.SERVER]


async def test_ava_health_is_ok_without_a_caller_key_while_its_database_answers(
    databases: Databases,
) -> None:
    async with _ava(databases.app) as ava:
        response = await ava.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


async def test_ava_health_is_503_while_its_database_is_unreachable() -> None:
    engine = create_async_engine(UNREACHABLE_DATABASE)
    async with _ava(engine) as ava:
        response = await ava.get("/health")
    await engine.dispose()
    assert response.status_code == 503
    assert response.json() == {"status": "not ready"}


async def test_health_checks_and_the_due_poll_leave_no_trace(
    databases: Databases, spans: InMemorySpanExporter
) -> None:
    async with _ava(databases.app) as ava:
        await ava.get("/health")
        await ava.get("/v1/daily-summaries/due", headers={"X-Caller-Key": CALLER_KEY})
        await ava.get("/v1/businesses", headers={"X-Caller-Key": CALLER_KEY})
    assert _server_spans(spans) == ["GET /v1/businesses"]


async def test_web_health_answers_without_asking_ava(spans: InMemorySpanExporter) -> None:
    def ava_down(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(500)

    async with httpx.AsyncClient(transport=httpx.MockTransport(ava_down)) as ava:
        web = create_web_app(web_settings(), ava, _record)
        transport = httpx.ASGITransport(app=web)
        async with httpx.AsyncClient(transport=transport, base_url="https://web") as browser:
            response = await browser.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert _server_spans(spans) == []


async def _record(_text: str) -> None:
    return None
