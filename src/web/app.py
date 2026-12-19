"""The web back end's app and its command: `ava-web run` (D22).

It serves the built Vue app and the /api routes. It holds the bot token (to
check logins), the caller key and the admin key; none of them reaches the
browser. Sessions are signed, HTTP-only cookies; every change needs the
session's CSRF token.
"""

import logging
from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import asynccontextmanager

import httpx
import typer
import uvicorn
from aiogram import Bot
from aiogram.exceptions import TelegramAPIError
from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException
from starlette.middleware.sessions import SessionMiddleware
from starlette.types import Scope

from ava.telemetry import (
    FASTAPI_OWN_TELEMETRY_OFF,
    Check,
    configure_tracing,
    heartbeat,
    inject_trace_context,
    instrument_app,
)
from ava.upload_limit import refuse_oversized_uploads
from ava_client import AvaClient
from bot.replies import lines_in
from bot.setup import step as setup_step
from web import (
    routes_account,
    routes_agreement,
    routes_assets,
    routes_business,
    routes_categories,
    routes_chat,
    routes_entries,
    routes_entry_fixes,
    routes_health,
    routes_receipts,
    routes_sheet,
    routes_whatsapp,
)
from web.routes_health import AVA_HEALTH_PATH
from web.sessions import SESSION_WEEK_SECONDS
from web.settings import WebSettings
from web.state import BAD_GATEWAY, YOSAN_FAILED, NotifyAdmin, StartSetup, TellPerson, WebState

SESSION_COOKIE = "ava_session"
SESSION_MAX_AGE_SECONDS = SESSION_WEEK_SECONDS  # the cookie's own limit, from the last visit
SERVICE_NAME = "ava-web"  # the name the pipeline's watcher looks for (AVA_WATCHED_SERVICES)
NOT_FOUND = 404
AVA_TIMEOUT_SECONDS = 60.0  # a streamed answer stays open while Ava writes
# Telegram's login script comes from telegram.org; its popup talks to oauth.telegram.org.
SECURITY_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; script-src 'self' https://telegram.org; "
        "frame-src https://oauth.telegram.org; img-src 'self' data:; "
        "style-src 'self' 'unsafe-inline'; connect-src 'self' https://oauth.telegram.org; "
        "frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "same-origin",
}

app = typer.Typer(no_args_is_help=True, help="Ava's web back end.")


@app.callback()
def main() -> None:
    """Keeps `run` a named command (`ava-web run`), as with the bot."""


log = logging.getLogger(__name__)


def telegram_notifier(bot: Bot | None, admin_telegram_id: int | None) -> NotifyAdmin:
    """Messages the admin, and only the admin; a failed notice never fails the request."""

    async def notify(text: str) -> None:
        if bot is None or admin_telegram_id is None:
            return
        try:
            # Plain text: a notice carries a name the newcomer typed.
            await bot.send_message(admin_telegram_id, text, parse_mode=None)
        except TelegramAPIError as error:
            log.warning("The admin notice wasn't sent: %s", type(error).__name__)

    return notify


def telegram_teller(bot: Bot | None) -> TellPerson:
    """Messages one person in plain text; a message that can't be sent never fails the
    request that caused it."""

    async def tell(telegram_user_id: int, text: str) -> None:
        if bot is None:
            return
        try:
            await bot.send_message(telegram_user_id, text, parse_mode=None)
        except TelegramAPIError as error:
            log.warning("The person's notice wasn't sent: %s", type(error).__name__)

    return tell


def telegram_setup_starter(bot: Bot | None) -> StartSetup:
    """The setup's first question and buttons, as the bot asks them (bot/setup.py); a
    message that can't be sent never fails the approval."""

    async def start(telegram_user_id: int, language: str | None) -> None:
        if bot is None:
            return
        text, buttons = setup_step([], lines_in(language))
        try:
            await bot.send_message(telegram_user_id, text, reply_markup=buttons, parse_mode=None)
        except TelegramAPIError as error:
            log.warning("The setup wasn't sent: %s", type(error).__name__)

    return start


ROUTE_MODULES = (
    routes_account,
    routes_agreement,
    routes_entries,
    routes_categories,
    routes_receipts,
    routes_business,
    routes_entry_fixes,
    routes_chat,
    routes_health,
    routes_assets,
    routes_sheet,
    routes_whatsapp,
)


def _ava_http(settings: WebSettings) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        base_url=settings.ava_url,
        timeout=AVA_TIMEOUT_SECONDS,
        event_hooks={"request": [inject_trace_context]},  # one trace from the browser into Ava
    )


def _add_sessions(web: FastAPI, settings: WebSettings) -> None:
    web.add_middleware(
        SessionMiddleware,
        secret_key=settings.require(settings.session_secret, "WEB_SESSION_SECRET"),
        session_cookie=SESSION_COOKIE,
        max_age=SESSION_MAX_AGE_SECONDS,
        same_site="lax",
        https_only=settings.cookie_secure,
    )


def create_web_app(
    settings: WebSettings,
    ava_http: httpx.AsyncClient | None = None,
    notify_admin: NotifyAdmin | None = None,
    start_setup: StartSetup | None = None,
    tell_person: TellPerson | None = None,
) -> FastAPI:
    """Tests pass Ava's client and recorders for the notices; otherwise they come from
    settings."""
    http = ava_http or _ava_http(settings)
    bot = (
        Bot(settings.telegram_bot_token)
        if notify_admin is None and settings.telegram_bot_token
        else None
    )

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncGenerator[None]:
        # The web back end is healthy while Ava's API answers it (ava/telemetry.py).
        async with heartbeat(ava_answers(http)):
            yield
        if ava_http is None:
            await http.aclose()
        if bot is not None:
            await bot.session.close()

    web = FastAPI(
        title="Ava web",
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        telemetry=FASTAPI_OWN_TELEMETRY_OFF,
    )
    caller_key = settings.require(settings.caller_key, "AVA_CALLER_KEY")
    notify = notify_admin or telegram_notifier(bot, settings.admin_telegram_id)
    starter = start_setup or telegram_setup_starter(bot)
    teller = tell_person or telegram_teller(bot)
    web.state.web = WebState(settings, AvaClient(http, caller_key), notify, starter, teller)
    _add_sessions(web, settings)
    web.middleware("http")(_security_headers)
    web.middleware("http")(refuse_oversized_uploads("/api/attachments"))
    web.exception_handler(httpx.TransportError)(_ava_unreachable)
    web.exception_handler(httpx.HTTPStatusError)(_ava_failed)
    instrument_app(web)
    for module in ROUTE_MODULES:
        web.include_router(module.router)
    if settings.static_dir.is_dir():
        web.mount("/", PageFiles(directory=settings.static_dir, html=True), name="app")
    return web


HASHED_FILES = "assets/"  # Vite names these by their content, so a kept copy is never stale
CACHE_FOREVER = "public, max-age=31536000, immutable"
# Everything else, index.html above all, is asked for again each time (the ETag keeps that
# cheap). Without it a browser keeps an old index.html after a deploy, and that page asks
# for script files the deploy removed.
CACHE_CHECK_AGAIN = "no-cache"


class PageFiles(StaticFiles):
    """The Vue app's files. Any other address (/entries, /ask) is one of its pages, which
    the app's router draws, so it gets index.html. An unknown /api/ or /assets/ address
    stays a 404: a page asking for an old build's script gets an error, not HTML."""

    async def get_response(self, path: str, scope: Scope) -> Response:
        try:
            response = await super().get_response(path, scope)
        except HTTPException as missing:
            if missing.status_code != NOT_FOUND or path.startswith(("api/", HASHED_FILES)):
                raise
            response = await super().get_response("index.html", scope)
            path = "index.html"
        is_hashed = path.startswith(HASHED_FILES)
        response.headers["Cache-Control"] = CACHE_FOREVER if is_hashed else CACHE_CHECK_AGAIN
        return response


def ava_answers(http: httpx.AsyncClient) -> Check:
    """The heartbeat's check: Yosan answers its /health, which needs no key."""

    async def check() -> None:
        response = await http.get(AVA_HEALTH_PATH)
        response.raise_for_status()

    return check


async def _ava_unreachable(_request: Request, error: Exception) -> Response:
    log.warning("Ava couldn't be reached: %s", type(error).__name__)
    return JSONResponse(
        {"detail": "Yosan can't be reached right now; try again in a minute"}, status_code=503
    )


async def _ava_failed(_request: Request, error: Exception) -> Response:
    """Yosan answered a call the route expected to succeed with an error status."""
    status = error.response.status_code if isinstance(error, httpx.HTTPStatusError) else None
    log.warning("Ava answered with an error: %s", status)
    return JSONResponse({"detail": YOSAN_FAILED}, status_code=BAD_GATEWAY)


async def _security_headers(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    response = await call_next(request)
    # A route's own, stricter header wins: an opened receipt keeps Ava's sandbox policy.
    for name, value in SECURITY_HEADERS.items():
        response.headers.setdefault(name, value)
    return response


@app.command()
def run(host: str = "127.0.0.1", port: int = 8080) -> None:
    """Serves the web app and its API; put HTTPS in front of it on the server."""
    provider = configure_tracing(SERVICE_NAME)
    try:
        uvicorn.run(create_web_app(WebSettings()), host=host, port=port)
    finally:
        if provider is not None:
            provider.shutdown()
