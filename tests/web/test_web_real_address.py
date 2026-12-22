"""The visitor's own address reaches the web back end behind Caddy (capacity check, item 11).

On the server Caddy reaches the web container through Docker's published port, so every
request arrives from the Docker bridge (172.x.0.1), with the visitor in X-Forwarded-For.
Uvicorn trusts that header only from 127.0.0.1, so without `WEB_TRUSTED_PROXIES` every
visitor looks like one address, and Turnstile and any per-address limit see only Caddy.
"""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

import httpx

from tests.support.web_harness import web_settings
from web.app import create_web_app
from web.messengers import Messengers

BRIDGE = ("172.18.0.1", 41000)  # Docker's gateway, as the container sees Caddy
VISITOR = "203.0.113.7"
FROM_AVA = {"X-Requested-With": "ava"}


@asynccontextmanager
async def browser_behind_caddy(
    trusted_proxies: str | None, seen: list[str | None]
) -> AsyncGenerator[httpx.AsyncClient]:
    async def record_visitor(_token: str, visitor: str | None) -> bool:
        seen.append(visitor)
        return False  # no code needed: only the address matters here

    async def no_notice(_text: str, _buttons: object) -> None:
        return None

    settings = web_settings(is_email_signin_on=True)
    if trusted_proxies is not None:
        settings = settings.model_copy(update={"trusted_proxies": trusted_proxies})
    async with httpx.AsyncClient(base_url="http://ava") as ava:
        app = create_web_app(settings, ava, no_notice, Messengers(), record_visitor)
        transport = httpx.ASGITransport(app=app, client=BRIDGE)
        async with httpx.AsyncClient(transport=transport, base_url="https://web") as browser:
            yield browser


async def _ask_code(browser: httpx.AsyncClient) -> None:
    body = {"email": "rina@example.com", "turnstile_token": "token"}
    headers = {**FROM_AVA, "X-Forwarded-For": f"{VISITOR}, {BRIDGE[0]}"}
    await browser.post("/api/login/email/code", json=body, headers=headers)


async def test_the_visitor_is_seen_when_the_bridge_is_trusted() -> None:
    seen: list[str | None] = []
    async with browser_behind_caddy("172.16.0.0/12", seen) as browser:
        await _ask_code(browser)
    assert seen == [VISITOR]


async def test_by_default_only_loopback_may_name_the_visitor() -> None:
    seen: list[str | None] = []
    async with browser_behind_caddy(None, seen) as browser:
        await _ask_code(browser)
    assert seen == [BRIDGE[0]]  # a forged X-Forwarded-For from anywhere else is ignored
