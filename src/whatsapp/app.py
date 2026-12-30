"""Puts the WhatsApp service together, and the `ava-whatsapp` command that runs it (D72).

    ava-whatsapp run    # needs WAHA_URL, WAHA_API_KEY, WAHA_WEBHOOK_HMAC_KEY, AVA_CALLER_KEY

WAHA posts each message to POST /webhook; Yosan answers through WAHA's API. Ava is reached
only through `ava_client`, like the bot and the web (D19). The service binds to this machine
or the compose network only: WAHA is its one caller.
"""

import asyncio
import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Final

import httpx
import typer
import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response
from tenacity import AsyncRetrying, retry_if_exception_type, stop_after_delay, wait_fixed

from ava.entries.files import MAX_FILE_BYTES
from ava.telemetry import (
    FASTAPI_OWN_TELEMETRY_OFF,
    configure_tracing,
    heartbeat,
    inject_trace_context,
    instrument_app,
)
from ava_client import AvaClient
from bot.language import ask_ava_for_languages
from pipeline.alerts import Alerts, alerts_from
from pipeline.settings import Settings as PipelineSettings
from whatsapp import webhook
from whatsapp.admin_notice import NewcomerNotice, newcomer_notice_from
from whatsapp.ban_watch import BanWatch, session_check
from whatsapp.context import ChatContext
from whatsapp.owner_notice import OwnerNotice, owner_notice_from
from whatsapp.settings import CheckedSettings, WhatsAppSettings
from whatsapp.startup_rekey import rekey_at_startup
from whatsapp.waha import WahaGateway

SERVICE_NAME = "ava-whatsapp"
WAHA_TIMEOUT_SECONDS = 10.0  # sends happen inside the webhook, so a hung call can't hold it
ANSWER_TIMEOUT_SECONDS = 60.0  # an answer streams from Ava for a while, as the bot's does
# Compose starts WAHA and this service together, and WAHA takes a few seconds to listen:
# without the wait, a cold start crashed once before the restart policy brought it back.
WAHA_START_WAIT_SECONDS = 30.0
WAHA_START_RETRY_SECONDS = 1.0
WEBHOOK_PATH = "/webhook"
HEALTH_PATH = "/health"
# httpx logs every request's URL at INFO, and WAHA's URLs carry the chat's LID or phone
# number (/lids/pn/628...): kept to warnings, so turning on INFO elsewhere can't log them.
HTTP_CLIENT_LOGGERS: Final = ("httpx", "httpcore")

app = typer.Typer(no_args_is_help=True, help="Yosan's WhatsApp service, behind WAHA.")


class WahaUnlockedError(RuntimeError):
    """WAHA answered a call that carried no API key."""


async def require_locked_waha(
    gateway: WahaGateway,
    wait_seconds: float = WAHA_START_WAIT_SECONDS,
    retry_seconds: float = WAHA_START_RETRY_SECONDS,
) -> None:
    """Refuses to start beside a WAHA without its key: anything on its network could drive
    the number. Compose can't demand the key without breaking `up` for everyone while
    WhatsApp is off, so the check is here (D72). It waits for WAHA to listen first; a WAHA
    still unreachable after the wait stops startup with the connection error."""
    retrying = AsyncRetrying(
        stop=stop_after_delay(wait_seconds),
        wait=wait_fixed(retry_seconds),
        retry=retry_if_exception_type(httpx.TransportError),
        reraise=True,
    )
    is_locked: bool = await retrying(gateway.demands_api_key)
    if not is_locked:
        raise WahaUnlockedError(
            "WAHA answers without an API key: set WAHA_API_KEY_SHA512 in .env "
            "(docs/deploy.md, WhatsApp), then restart waha"
        )


@app.callback()
def main() -> None:
    """Without this, Typer makes a lone command the root, and `ava-whatsapp run` fails."""


@dataclass(frozen=True)
class TelegramNotices:
    """What the service sends to Telegram: the admin's newcomer notice (D89) and the owner's
    notice that a WhatsApp joined (bug 138d). Tests pass recorders."""

    newcomers: NewcomerNotice
    owners: OwnerNotice


def create_whatsapp_app(
    settings: CheckedSettings,
    waha_transport: httpx.AsyncBaseTransport | None = None,
    ava_transport: httpx.AsyncBaseTransport | None = None,
    alerts: Alerts | None = None,
    notices: TelegramNotices | None = None,
) -> FastAPI:
    """The app. Tests pass stand-ins for WAHA, Ava, the alerts and the Telegram notices, so
    none is needed."""
    waha_http = httpx.AsyncClient(transport=waha_transport, timeout=WAHA_TIMEOUT_SECONDS)
    ava_http = httpx.AsyncClient(
        transport=ava_transport,
        base_url=settings.ava_url,
        timeout=ANSWER_TIMEOUT_SECONDS,
        event_hooks={"request": [inject_trace_context]},
    )
    gateway = WahaGateway(
        waha_http,
        settings.waha_url,
        settings.waha_api_key,
        settings.waha_session,
        settings.webhook_key,
        MAX_FILE_BYTES,  # Ava's own limit for a receipt
    )
    pipeline_settings = PipelineSettings()
    notices = notices or TelegramNotices(
        newcomer_notice_from(pipeline_settings), owner_notice_from(pipeline_settings)
    )
    context = ChatContext(
        AvaClient(ava_http, settings.caller_key, "whatsapp"),
        gateway,
        settings.web_url,
        newcomers=notices.newcomers,
        owners=notices.owners,
        is_web_signup_on=settings.is_web_signup_on,
        is_reports_on=settings.is_reports_on,
        is_assets_open=settings.is_assets_open,
        support_email=settings.support_email,
        is_offer_told=settings.is_offer_told,
    )
    admin_alerts = alerts or alerts_from(pipeline_settings)
    watch = BanWatch(admin_alerts)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncGenerator[None]:
        await require_locked_waha(gateway)
        await ask_ava_for_languages(context.client)  # D154: Ava's offered languages
        # In the background: replies never wait for the clean-up (startup_rekey.py).
        rekey = asyncio.create_task(rekey_at_startup(gateway, context.whatsapp, admin_alerts))
        async with heartbeat(session_check(gateway)):  # W2: stops while WAHA isn't WORKING
            yield
        rekey.cancel()
        await waha_http.aclose()
        await ava_http.aclose()

    whatsapp = FastAPI(
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        telemetry=FASTAPI_OWN_TELEMETRY_OFF,
    )
    instrument_app(whatsapp)

    @whatsapp.get(HEALTH_PATH)
    async def health() -> JSONResponse:
        return JSONResponse({"status": "ok"})

    @whatsapp.post(WEBHOOK_PATH)
    async def receive(request: Request) -> Response:
        return await webhook.receive(request, context, watch)

    return whatsapp


def quiet_http_client_logs() -> None:
    """Keeps the HTTP clients' own logs to warnings and worse (no request URLs)."""
    for name in HTTP_CLIENT_LOGGERS:
        logging.getLogger(name).setLevel(logging.WARNING)


@app.command()
def run(host: str = "127.0.0.1", port: int = 8090) -> None:
    """Answers WhatsApp messages until stopped. Inside compose, WAHA reaches it by name."""
    quiet_http_client_logs()
    provider = configure_tracing(SERVICE_NAME)
    try:
        whatsapp = create_whatsapp_app(WhatsAppSettings().checked())
        # No access log: a line per message would say who wrote when; the traces say enough.
        uvicorn.run(whatsapp, host=host, port=port, access_log=False)
    finally:
        if provider is not None:
            provider.shutdown()
