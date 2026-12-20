"""With EMAIL_SIGNIN_ON off, the email routes don't exist (D82): each answers 404 before the
page check, the session, Turnstile or Ava, so "off" holds for a direct call too."""

import httpx
import pytest

from tests.web_harness import web_settings
from web.app import create_web_app
from web.messengers import Messengers

FROM_AVA = {"X-Requested-With": "ava"}  # the page's own header, so only the switch refuses

EMAIL_ROUTES: list[tuple[str, str, dict[str, object]]] = [
    ("POST", "/api/login/email/code", {"email": "rina@example.com", "turnstile_token": "t"}),
    ("POST", "/api/login/email", {"email": "rina@example.com", "code": "123456"}),
    (
        "POST",
        "/api/login/password",
        {"email": "rina@example.com", "password": "x" * 12, "turnstile_token": "t"},
    ),
    (
        "POST",
        "/api/account/email/code",
        {"email": "rina@example.com", "turnstile_token": "t", "accepted_notice_version": 1},
    ),
    (
        "POST",
        "/api/account/email",
        {"email": "rina@example.com", "code": "123456", "accepted_notice_version": 1},
    ),
    ("DELETE", "/api/account/email", {}),
    ("PUT", "/api/account/password", {"password": "kopi susu tiap pagi"}),
    (
        "POST",
        "/api/login/password-reset",
        {"email": "rina@example.com", "code": "123456", "password": "kopi susu tiap pagi"},
    ),
]


async def _answer_switched(
    is_on: bool, method: str, path: str, body: dict[str, object]
) -> tuple[int, list[str], list[str]]:
    """The route's status, every call that reached Ava, and every Turnstile check made."""
    ava_calls: list[str] = []
    checks: list[str] = []

    def ava_answers(request: httpx.Request) -> httpx.Response:
        ava_calls.append(request.url.path)
        return httpx.Response(503, json={"detail": "no sender"})

    async def count_check(token: str, _visitor: str | None) -> bool:
        checks.append(token)
        return True

    async def no_notice(_text: str, _buttons: object) -> None:
        return None

    settings = web_settings(is_email_signin_on=is_on)
    ava = httpx.AsyncClient(transport=httpx.MockTransport(ava_answers), base_url="http://ava")
    async with ava:
        app = create_web_app(settings, ava, no_notice, Messengers(), count_check)
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="https://web") as browser:
            answer = await browser.request(method, path, json=body, headers=FROM_AVA)
    return answer.status_code, ava_calls, checks


@pytest.mark.parametrize(("method", "path", "body"), EMAIL_ROUTES)
async def test_an_email_route_is_not_there_while_email_sign_in_is_off(
    method: str, path: str, body: dict[str, object]
) -> None:
    status, ava_calls, checks = await _answer_switched(False, method, path, body)
    assert status == 404
    assert ava_calls == []
    assert checks == []


async def test_the_code_request_is_there_once_email_sign_in_is_on() -> None:
    method, path, body = EMAIL_ROUTES[0]
    status, ava_calls, checks = await _answer_switched(True, method, path, body)
    assert status == 503  # reached Ava, which has no sender in this test
    assert ava_calls == ["/v1/email-codes"]
    assert checks == ["t"]
