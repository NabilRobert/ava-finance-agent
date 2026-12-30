"""The web's sign-in (D21, D22): only fresh data Telegram signed for our bot starts a session.
A Telegram on no account starts a newcomer only from Create an account; Sign in opens nothing,
and "Create an account" after it starts the newcomer from the kept login.
"""

import time
from collections.abc import AsyncGenerator
from pathlib import Path

import httpx
import pytest
from sqlalchemy import select

from ava.content.tables import users
from bot.replies import newcomer_notice
from web import sessions

from ..conftest import Databases
from ..support.web_harness import SECRETS, Web, ava_http, signed_login, web_for
from ..support.whatsapp_people import ready_person

PERSON_ID = 777
FROM_AVA = {"X-Requested-With": "ava"}
CREATE_AN_ACCOUNT = "/api/login?sign_up=true"
SIGN_UP_WITH_KEPT_LOGIN = "/api/login/telegram/sign-up"


@pytest.fixture
async def web(databases: Databases, tmp_path: Path) -> AsyncGenerator[Web]:
    async with ava_http(databases, tmp_path) as ava, web_for(ava) as harness:
        yield harness


async def test_a_signed_login_starts_a_session_in_an_http_only_cookie(web: Web) -> None:
    login = signed_login(PERSON_ID)
    response = await web.browser.post(CREATE_AN_ACCOUNT, json=login, headers=FROM_AVA)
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
        # Ava's offered languages, Japanese off (D154); the page puts them in its own order.
        "languages": ["en", "id"],
        "fallback_language": "en",
        "support_email": None,
        "offer": None,  # no price while plans have no start day (D160)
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
        await web.browser.post(CREATE_AN_ACCOUNT, json=signed_login(PERSON_ID), headers=FROM_AVA),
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


async def _post_login(web: Web, sign_up: str | None = None) -> httpx.Response:
    """Posts a signed login; `sign_up` is the query's value, None to send none (Sign in)."""
    path = "/api/login" if sign_up is None else f"/api/login?sign_up={sign_up}"
    return await web.browser.post(path, json=signed_login(PERSON_ID), headers=FROM_AVA)


async def _people_with_this_telegram(databases: Databases) -> int:
    async with databases.app.connect() as connection:
        found = await connection.execute(
            select(users.c.user_id).where(users.c.telegram_user_id == PERSON_ID)
        )
        return len(found.all())


async def test_an_unknown_telegram_on_sign_in_answers_no_account_and_keeps_nothing(
    web: Web, databases: Databases
) -> None:
    refused = await _post_login(web)
    assert refused.status_code == 404
    assert refused.json() == {
        "detail": "no Yosan account uses this Telegram",
        "reason": "no_account",
    }
    assert (await web.browser.get("/api/me")).json()["signed_in"] is False
    assert await _people_with_this_telegram(databases) == 0


async def test_an_unknown_telegram_on_create_an_account_gets_the_agreement_step(web: Web) -> None:
    await _post_login(web, "true")
    me = (await web.browser.get("/api/me")).json()
    assert (me["status"], me["needs_agreement"]) == ("unregistered", True)


async def test_create_an_account_after_no_account_starts_the_telegram_newcomer(web: Web) -> None:
    """With email sign-in and web sign-up both off, as this fixture is: Telegram needs neither."""
    await _post_login(web, "false")
    await web.browser.get("/api/me")  # the page may look in between: the kept login outlives it
    started = await web.browser.post(SIGN_UP_WITH_KEPT_LOGIN, headers=FROM_AVA)
    assert started.json()["status"] == "unregistered"
    me = (await web.browser.get("/api/me")).json()
    assert (me["status"], me["needs_agreement"], me["display_name"]) == (
        "unregistered",
        True,
        "Tester",
    )


async def test_the_telegram_sign_up_route_with_nothing_kept_answers_gone(web: Web) -> None:
    gone = await web.browser.post(SIGN_UP_WITH_KEPT_LOGIN, headers=FROM_AVA)
    assert gone.status_code == 410
    assert (await web.browser.get("/api/me")).json()["signed_in"] is False


async def test_a_kept_telegram_login_older_than_the_window_answers_gone(
    web: Web, monkeypatch: pytest.MonkeyPatch
) -> None:
    await _post_login(web)
    later = time.time() + sessions.SIGNUP_WINDOW_SECONDS + 1
    monkeypatch.setattr(sessions.time, "time", lambda: later)
    assert (await web.browser.post(SIGN_UP_WITH_KEPT_LOGIN, headers=FROM_AVA)).status_code == 410
    assert (await web.browser.get("/api/me")).json()["signed_in"] is False


@pytest.mark.parametrize("sign_up", ["true", "false", None])
async def test_a_known_telegram_signs_in_on_either_way(
    web: Web, databases: Databases, sign_up: str | None
) -> None:
    """A real sign-in, with its notice to Telegram: a newcomer session for a known Telegram
    would look the same in /api/me, which finds the account, but would send none."""
    await ready_person(databases.app, telegram_user_id=PERSON_ID)
    signed_in = await _post_login(web, sign_up)
    assert signed_in.json()["status"] == "approved"
    me = (await web.browser.get("/api/me")).json()
    assert (me["signed_in"], me["needs_agreement"]) == (True, False)
    assert [told[0] for told in web.told_with_buttons] == [PERSON_ID]
