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
from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException
from starlette.middleware.sessions import SessionMiddleware
from starlette.types import Scope
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

from ava.limits.upload_limit import refuse_oversized_uploads
from ava.request.sensitive_names import answer_sensitive_names
from ava.telemetry import (
    FASTAPI_OWN_TELEMETRY_OFF,
    Check,
    configure_tracing,
    heartbeat,
    inject_trace_context,
    instrument_app,
)
from ava_client import AvaClient
from bot.language import ask_ava_for_languages
from web.messengers import (
    NO_MESSENGERS,
    Messengers,
    telegram_button_teller,
    telegram_notifier,
    telegram_setup_starter,
    telegram_teller,
)
from web.routes import (
    account,
    agreement,
    announcements,
    assets,
    bell,
    business,
    categories,
    chat,
    code_report,
    email,
    entries,
    entry_fixes,
    freezing,
    health,
    payments,
    plan,
    receipts,
    reports,
    sheet,
    sign_up,
    signin,
    usernames,
    whatsapp,
)
from web.routes.health import AVA_HEALTH_PATH
from web.sessions import SESSION_WEEK_SECONDS
from web.settings import WebSettings
from web.state import (
    BAD_GATEWAY,
    YOSAN_FAILED,
    NotifyAdmin,
    SessionEndedError,
    WebState,
    session_ended,
    watch_for_ended_sessions,
)
from web.turnstile import TurnstileCheck, cloudflare_check

SESSION_COOKIE = "ava_session"
SESSION_MAX_AGE_SECONDS = SESSION_WEEK_SECONDS  # the cookie's own limit, from the last visit
SERVICE_NAME = "ava-web"  # the name the pipeline's watcher looks for (AVA_WATCHED_SERVICES)
NOT_FOUND = 404
AVA_TIMEOUT_SECONDS = 60.0  # a streamed answer stays open while Ava writes
# Telegram's login script comes from telegram.org; its popup talks to oauth.telegram.org.
# Cloudflare Turnstile (D74) loads its script and draws its check in a frame, both from
# challenges.cloudflare.com. Images may be blob: for the proof a person checks before it is
# sent (plan/ProofCheck.vue): only the page's own script can make a blob: address.
SECURITY_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; script-src 'self' https://telegram.org "
        "https://challenges.cloudflare.com; "
        "frame-src https://oauth.telegram.org https://challenges.cloudflare.com; "
        "img-src 'self' data: blob:; "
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


ROUTE_MODULES = (
    account,
    signin,
    email,
    sign_up,
    code_report,
    agreement,
    entries,
    categories,
    receipts,
    freezing,  # before business, whose /{action} route would take its paths
    business,
    entry_fixes,
    chat,
    health,
    assets,
    sheet,
    whatsapp,
    reports,
    payments,
    plan,
    bell,
    announcements,
    usernames,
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
    given: Messengers = NO_MESSENGERS,
    check_turnstile: TurnstileCheck | None = None,
) -> FastAPI:
    """Tests pass Ava's client, recorders for the notices and a Turnstile check; otherwise
    they come from settings."""
    http = ava_http or _ava_http(settings)
    watch_for_ended_sessions(http)
    bot = (
        Bot(settings.telegram_bot_token)
        if notify_admin is None and settings.telegram_bot_token
        else None
    )

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncGenerator[None]:
        await ask_ava_for_languages(web.state.web.ava)  # D154: for /api/me's pickers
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
    web.state.web = WebState(
        settings,
        AvaClient(http, caller_key, "web"),
        notify,
        given.start_setup or telegram_setup_starter(bot),
        given.tell_person or telegram_teller(bot),
        given.tell_with_buttons or telegram_button_teller(bot),
        check_turnstile or cloudflare_check(settings.turnstile_secret_key),
    )
    _add_sessions(web, settings)
    # The visitor's own address for Turnstile and limits (request.client), named by Caddy.
    web.add_middleware(ProxyHeadersMiddleware, trusted_hosts=settings.trusted_proxies)
    web.middleware("http")(_security_headers)
    web.middleware("http")(refuse_oversized_uploads("/api/attachments"))
    web.middleware("http")(refuse_oversized_uploads("/api/plan/request/proofs"))
    web.exception_handler(httpx.TransportError)(_ava_unreachable)
    web.exception_handler(httpx.HTTPStatusError)(_ava_failed)
    web.exception_handler(SessionEndedError)(session_ended)
    # The browser's entry names are checked here as Yosan checks them, and answered alike.
    answer_sensitive_names(web)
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
