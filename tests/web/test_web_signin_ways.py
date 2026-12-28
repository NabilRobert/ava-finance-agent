"""What the page needs for email sign-in (D82): the switch that shows it, Turnstile allowed
by the CSP, and the account's own sign-in ways for Account's "Masuk & keamanan" card."""

from collections.abc import AsyncGenerator
from pathlib import Path

import httpx
import pytest

from ava.signin.email_sender import FakeEmailSender
from ava.signin.email_terms import NOTICE_VERSION as EMAIL_NOTICE_VERSION
from ava.signin.passwords import MIN_PASSWORD_LENGTH
from web.app import create_web_app
from web.messengers import Messengers

from ..conftest import Databases
from ..support.web_harness import ava_http, web_for, web_settings
from ..support.whatsapp_people import add_email, ready_person
from .test_web_email import PASSWORD, RINA, EmailWeb

TURNSTILE = "https://challenges.cloudflare.com"


async def _no_notice(_text: str, _buttons: object) -> None:
    return None


@pytest.fixture
async def email_web(databases: Databases, tmp_path: Path) -> AsyncGenerator[EmailWeb]:
    await add_email(databases.app, await ready_person(databases.app, username=None), RINA)
    sender = FakeEmailSender()
    async with (
        ava_http(databases, tmp_path, email_sender=sender) as ava,
        web_for(ava, is_email_signin_on=True) as web,
    ):
        yield EmailWeb(web, sender)


async def _signed_out_page(update: dict[str, object]) -> tuple[dict[str, object], str]:
    """`/api/me` for someone signed out, and its CSP, with these settings changed."""
    settings = web_settings().model_copy(update=update)
    async with httpx.AsyncClient(base_url="http://ava") as ava:
        app = create_web_app(settings, ava, _no_notice, Messengers())
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="https://web") as browser:
            answer = await browser.get("/api/me")
    return answer.json(), answer.headers["Content-Security-Policy"]


async def test_email_sign_in_is_hidden_until_it_is_switched_on() -> None:
    me, _ = await _signed_out_page({"turnstile_site_key": "site-key"})
    assert me["email_signin"] is False


async def test_email_sign_in_shows_when_switched_on_with_a_turnstile_key() -> None:
    me, _ = await _signed_out_page({"email_signin_on": True, "turnstile_site_key": "site-key"})
    assert me["email_signin"] is True


async def test_email_sign_in_stays_hidden_without_a_turnstile_key() -> None:
    me, _ = await _signed_out_page({"email_signin_on": True})
    assert me["email_signin"] is False


async def test_the_page_may_load_turnstile() -> None:
    _, csp = await _signed_out_page({})
    rules = dict(rule.strip().split(" ", 1) for rule in csp.split(";"))
    assert TURNSTILE in rules["script-src"]
    assert TURNSTILE in rules["frame-src"]


async def test_the_page_may_draw_a_file_it_made_itself_and_no_other_site_s() -> None:
    _, csp = await _signed_out_page({})
    rules = dict(rule.strip().split(" ", 1) for rule in csp.split(";"))
    assert rules["img-src"].split() == ["'self'", "data:", "blob:"]


async def test_the_account_shows_its_own_sign_in_ways(email_web: EmailWeb) -> None:
    await email_web.sign_in()
    before = (await email_web.web.browser.get("/api/account/sign-in-ways")).json()
    await email_web.web.browser.put(
        "/api/account/password", json={"password": PASSWORD}, headers=email_web.web.change_headers()
    )
    after = (await email_web.web.browser.get("/api/account/sign-in-ways")).json()
    assert before == {
        "email": RINA,
        "has_password": False,
        "password_min_length": MIN_PASSWORD_LENGTH,
        "has_telegram": True,
        "username": None,
        "email_notice_version": EMAIL_NOTICE_VERSION,
        "can_remove_email": True,
    }
    assert after["has_password"] is True


async def test_sign_in_ways_need_a_session(email_web: EmailWeb) -> None:
    assert (await email_web.web.browser.get("/api/account/sign-in-ways")).status_code == 401
