"""The web's sign-in (D21, D22): only fresh data Telegram signed for our bot starts a session."""

from collections.abc import AsyncGenerator
from pathlib import Path

import httpx
import pytest
from sqlalchemy import select

from ava.content.tables import users
from bot.replies import newcomer_notice
from tests.conftest import Databases
from tests.support.web_harness import SECRETS, Web, ava_http, signed_login, web_for

PERSON_ID = 777
FROM_AVA = {"X-Requested-With": "ava"}


@pytest.fixture
async def web(databases: Databases, tmp_path: Path) -> AsyncGenerator[Web]:
    async with ava_http(databases, tmp_path) as ava, web_for(ava) as harness:
        yield harness


async def test_a_signed_login_starts_a_session_in_an_http_only_cookie(web: Web) -> None:
    response = await web.browser.post("/api/login", json=signed_login(PERSON_ID), headers=FROM_AVA)
    cookie = response.headers["set-cookie"].lower()
    assert response.status_code == 200
    assert "httponly" in cookie and "secure" in cookie and "samesite=lax" in cookie


async def test_a_forged_signature_is_refused(web: Web) -> None:
    login = signed_login(PERSON_ID) | {"hash": "0" * 64}
    response = await web.browser.post("/api/login", json=login, headers=FROM_AVA)
    assert (response.status_code, response.json()["detail"]) == (
        401,
        "Telegram login refused: forged",
    )


async def test_altered_login_data_is_refused(web: Web) -> None:
    login = signed_login(PERSON_ID) | {"id": PERSON_ID + 1}  # someone else's account
    response = await web.browser.post("/api/login", json=login, headers=FROM_AVA)
    assert response.status_code == 401


async def test_an_added_field_breaks_the_signature(web: Web) -> None:
    login = signed_login(PERSON_ID) | {"is_admin": "yes"}
    response = await web.browser.post("/api/login", json=login, headers=FROM_AVA)
    assert response.status_code == 401


async def test_stale_login_data_is_refused(web: Web) -> None:
    two_hours = 2 * 60 * 60
    login = signed_login(PERSON_ID, age_seconds=two_hours)
    response = await web.browser.post("/api/login", json=login, headers=FROM_AVA)
    assert response.json()["detail"] == "Telegram login refused: stale"


async def test_login_data_from_the_future_is_refused(web: Web) -> None:
    login = signed_login(PERSON_ID, age_seconds=-10 * 60)
    response = await web.browser.post("/api/login", json=login, headers=FROM_AVA)
    assert response.status_code == 401


async def test_signing_in_needs_avas_own_page(web: Web) -> None:
    response = await web.browser.post("/api/login", json=signed_login(PERSON_ID))
    assert response.status_code == 403


async def test_a_newcomer_is_let_in_and_only_the_admin_is_told_once(
    web: Web, databases: Databases
) -> None:
    first = await web.sign_in(PERSON_ID)
    await web.sign_in(PERSON_ID)
    me = (await web.browser.get("/api/me")).json()
    entries = await web.browser.get("/api/entries")
    assert first["status"] == "approved"
    assert (me["signed_in"], me["status"], me["is_admin"]) == (True, "approved", False)
    assert entries.status_code == 200
    async with databases.app.connect() as connection:
        user_id = await connection.scalar(
            select(users.c.user_id).where(users.c.telegram_user_id == PERSON_ID)
        )
    expected = newcomer_notice("Tester", f"tester{PERSON_ID}", PERSON_ID, str(user_id))
    assert web.notices == [expected]


async def test_signed_out_requests_are_refused(web: Web) -> None:
    me = (await web.browser.get("/api/me")).json()
    entries = await web.browser.get("/api/entries")
    bot = {
        "bot_username": "ava_test_bot",
        "bot_id": "42",
        "turnstile_site_key": None,
        "email_signin": False,
        "web_signup": False,
    }
    assert me == {"signed_in": False, **bot}
    assert entries.status_code == 401


async def test_a_change_without_the_csrf_token_is_refused(web: Web) -> None:
    await web.sign_in(PERSON_ID)
    without = await web.browser.post("/api/entries/drafts", json={"text": "kopi 35rb"})
    wrong = await web.browser.post(
        "/api/entries/drafts", json={"text": "kopi 35rb"}, headers={"X-CSRF-Token": "guess"}
    )
    # The person is still pending, so Ava would refuse with 403 too: check whose refusal it is.
    for response in (without, wrong):
        assert response.status_code == 403
        assert "X-CSRF-Token" in response.json()["detail"]


async def test_signing_out_ends_the_session(web: Web) -> None:
    await web.sign_in(PERSON_ID)
    await web.browser.post("/api/logout", headers=web.change_headers())
    assert (await web.browser.get("/api/me")).json()["signed_in"] is False


async def test_the_browser_never_receives_a_server_secret(web: Web) -> None:
    responses = [
        await web.browser.post("/api/login", json=signed_login(PERSON_ID), headers=FROM_AVA),
        await web.browser.get("/api/me"),
        await web.browser.get("/api/entries"),
        await web.browser.get("/api/businesses"),
    ]
    seen = " ".join(response.text + str(response.headers) for response in responses)
    assert not [secret for secret in SECRETS if secret in seen]


async def test_the_page_gets_the_bots_id_but_never_its_secret(web: Web) -> None:
    me = await web.browser.get("/api/me")
    assert me.json()["bot_id"] == "42"
    assert "TEST-WEB-TOKEN" not in me.text


async def test_every_response_carries_the_security_headers(web: Web) -> None:
    response = await web.browser.get("/api/me")
    policy = response.headers["content-security-policy"]
    assert "frame-ancestors 'none'" in policy and "script-src 'self' https://telegram.org" in policy
    assert response.headers["x-content-type-options"] == "nosniff"


async def test_ava_being_down_is_a_clear_503() -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    down = httpx.AsyncClient(transport=httpx.MockTransport(refuse), base_url="http://ava")
    async with down, web_for(down) as web:
        response = await web.browser.post(
            "/api/login", json=signed_login(PERSON_ID), headers=FROM_AVA
        )
    assert response.status_code == 503
    assert "can't be reached" in response.json()["detail"]


async def test_an_error_page_from_ava_is_not_passed_on() -> None:
    def answer(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/people/telegram":
            return httpx.Response(
                200,
                json={
                    "user_id": "u1",
                    "status": "approved",
                    "is_new": False,
                    "needs_agreement": False,
                },
            )
        return httpx.Response(500, text="<html>Internal Server Error</html>")

    broken = httpx.AsyncClient(transport=httpx.MockTransport(answer), base_url="http://ava")
    async with broken, web_for(broken) as web:
        await web.sign_in(PERSON_ID)
        response = await web.browser.get("/api/businesses")
    assert response.status_code == 502
    assert "<html>" not in response.text
