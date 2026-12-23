"""When Yosan answers the web back end with an error, or can't be reached mid-question, the
browser hears it in words, never a bare 500 or an empty answer."""

import json
import uuid
from collections.abc import AsyncGenerator, Callable
from contextlib import asynccontextmanager

import httpx
from aiogram.types import InlineKeyboardMarkup

from web.app import create_web_app

from ..support.web_harness import signed_login, web_settings

PERSON_ID = 4242
KNOWN_PERSON = {
    "user_id": str(uuid.uuid4()),
    "status": "approved",
    "is_new": False,
    "needs_agreement": False,
}
BAD_GATEWAY = 502

AvaHandler = Callable[[httpx.Request], httpx.Response]


@asynccontextmanager
async def browser_for(ava: AvaHandler) -> AsyncGenerator[httpx.AsyncClient]:
    """The web back end in front of a fake Ava; an unhandled error comes back as a 500."""
    ava_http = httpx.AsyncClient(transport=httpx.MockTransport(ava), base_url="http://ava")

    async def ignore(_text: str, _buttons: InlineKeyboardMarkup | None) -> None:
        return None

    app = create_web_app(web_settings(), ava_http, ignore)
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="https://web") as browser:
        yield browser


async def _sign_in(browser: httpx.AsyncClient) -> str:
    response = await browser.post(
        "/api/login", json=signed_login(PERSON_ID), headers={"X-Requested-With": "ava"}
    )
    assert response.status_code == 200
    return str(response.json()["csrf_token"])


def _known_person_else(other: AvaHandler) -> AvaHandler:
    def ava(request: httpx.Request) -> httpx.Response:
        if request.method == "POST" and request.url.path == "/v1/people/telegram":
            return httpx.Response(200, json=KNOWN_PERSON)
        return other(request)

    return ava


def _crash(_request: httpx.Request) -> httpx.Response:
    return httpx.Response(500, text="Internal Server Error")


async def test_me_says_yosan_failed_when_yosan_answers_with_an_error() -> None:
    async with browser_for(_known_person_else(_crash)) as browser:
        await _sign_in(browser)
        me = await browser.get("/api/me")
    assert me.status_code == BAD_GATEWAY
    assert "Yosan" in me.json()["detail"]


async def test_signing_in_says_yosan_failed_when_yosan_is_busy() -> None:
    def busy(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, json={"detail": "busy"})

    async with browser_for(busy) as browser:
        response = await browser.post(
            "/api/login", json=signed_login(PERSON_ID), headers={"X-Requested-With": "ava"}
        )
    assert response.status_code == BAD_GATEWAY


async def _ask(ava: AvaHandler) -> list[dict[str, object]]:
    async with browser_for(_known_person_else(ava)) as browser:
        csrf_token = await _sign_in(browser)
        answer = await browser.post(
            "/api/questions", json={"question": "berapa?"}, headers={"X-CSRF-Token": csrf_token}
        )
    return [json.loads(line) for line in answer.text.splitlines()]


async def test_a_question_while_yosan_is_unreachable_ends_with_an_error_event() -> None:
    def unreachable(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    events = await _ask(unreachable)
    assert [event["type"] for event in events] == ["error"]


async def test_a_question_yosan_crashes_on_ends_with_an_error_event() -> None:
    events = await _ask(_crash)
    assert [event["type"] for event in events] == ["error"]
