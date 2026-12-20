"""Email sign-in on the web back end (D73, D74): Turnstile before a code, a session from
the code, an email sign-up's way through the agreement, and the password change that keeps
this browser signed in while the others are signed out.
"""

from collections.abc import AsyncGenerator
from pathlib import Path

import httpx
import pytest

from ava.email_sender import FakeEmailSender
from tests.ava_client import headers
from tests.conftest import Databases
from tests.web_harness import Web, ava_http, web_for

RINA = "rina@example.com"
PASSWORD = "kopi susu tiap pagi"  # noqa: S105 (a test password)
FROM_AVA = {"X-Requested-With": "ava"}


class EmailWeb:
    def __init__(self, web: Web, sender: FakeEmailSender) -> None:
        self.web = web
        self.sender = sender

    async def ask_code(self, email: str = RINA) -> httpx.Response:
        body = {"email": email, "turnstile_token": "token-from-the-widget"}
        return await self.web.browser.post("/api/login/email/code", json=body, headers=FROM_AVA)

    async def sign_in(self, email: str = RINA) -> httpx.Response:
        await self.ask_code(email)
        body = {"email": email, "code": self.sender.last_code_to(email)}
        answer = await self.web.browser.post("/api/login/email", json=body, headers=FROM_AVA)
        self.web.csrf_token = str(answer.json().get("csrf_token", ""))
        return answer


@pytest.fixture
async def email_web(databases: Databases, tmp_path: Path) -> AsyncGenerator[EmailWeb]:
    sender = FakeEmailSender()
    async with (
        ava_http(databases, tmp_path, email_sender=sender) as ava,
        web_for(ava, is_email_signin_on=True) as web,
    ):
        yield EmailWeb(web, sender)


async def _refusing_turnstile(_token: str, _visitor: str | None) -> bool:
    return False


async def test_a_code_signs_up_and_the_session_owes_the_agreement(email_web: EmailWeb) -> None:
    signed_up = await email_web.sign_in()
    me = (await email_web.web.browser.get("/api/me")).json()
    assert signed_up.json()["is_new"] is True
    assert me["signed_in"] is True
    assert me["needs_agreement"] is True
    assert me["has_telegram"] is False
    assert me["is_admin"] is False


async def test_an_email_sign_up_accepts_and_waits_for_a_chat(email_web: EmailWeb) -> None:
    await email_web.sign_in()
    accepted = await email_web.web.accept_agreement()
    me = (await email_web.web.browser.get("/api/me")).json()
    assert accepted.status_code == 200
    assert me["needs_agreement"] is False
    assert me["status"] == "pending"  # until Telegram is connected (D73)
    assert email_web.web.notices == []  # the admin hears only once a chat is connected


async def test_an_email_sign_up_cant_read_entries_before_a_chat(email_web: EmailWeb) -> None:
    await email_web.sign_in()
    await email_web.web.accept_agreement()
    entries = await email_web.web.browser.get("/api/entries")
    assert entries.status_code == 403


async def test_turnstile_refusing_sends_no_code(databases: Databases, tmp_path: Path) -> None:
    sender = FakeEmailSender()
    async with (
        ava_http(databases, tmp_path, email_sender=sender) as ava,
        web_for(ava, _refusing_turnstile, is_email_signin_on=True) as web,
    ):
        body = {"email": RINA, "turnstile_token": "a-bot's-token"}
        refused = await web.browser.post("/api/login/email/code", json=body, headers=FROM_AVA)
    assert refused.status_code == 403
    assert sender.sent == []


async def test_turnstile_refusing_checks_no_password(databases: Databases, tmp_path: Path) -> None:
    async with (
        ava_http(databases, tmp_path) as ava,
        web_for(ava, _refusing_turnstile, is_email_signin_on=True) as web,
    ):
        body = {"email": RINA, "password": PASSWORD, "turnstile_token": "a-bot's-token"}
        refused = await web.browser.post("/api/login/password", json=body, headers=FROM_AVA)
    assert refused.status_code == 403  # Ava never sees the guess (bug 63)


async def test_signing_in_needs_the_page_header(email_web: EmailWeb) -> None:
    body = {"email": RINA, "turnstile_token": "token"}
    refused = await email_web.web.browser.post("/api/login/email/code", json=body)
    assert refused.status_code == 403
    assert email_web.sender.sent == []


async def test_a_password_signs_in_after_it_is_set(email_web: EmailWeb) -> None:
    await email_web.sign_in()
    changed = await email_web.web.browser.put(
        "/api/account/password", json={"password": PASSWORD}, headers=email_web.web.change_headers()
    )
    email_web.web.csrf_token = changed.json()["csrf_token"]
    await email_web.web.browser.post("/api/logout", headers=email_web.web.change_headers())
    body = {"email": RINA, "password": PASSWORD, "turnstile_token": "token-from-the-widget"}
    signed_in = await email_web.web.browser.post("/api/login/password", json=body, headers=FROM_AVA)
    assert changed.status_code == 200
    assert signed_in.status_code == 200
    assert (await email_web.web.browser.get("/api/me")).json()["signed_in"] is True


async def test_a_password_change_keeps_this_browser_and_signs_out_the_others(
    email_web: EmailWeb,
) -> None:
    await email_web.sign_in()
    other_browser = email_web.web.copied_browser()
    changed = await email_web.web.browser.put(
        "/api/account/password", json={"password": PASSWORD}, headers=email_web.web.change_headers()
    )
    here = (await email_web.web.browser.get("/api/me")).json()
    there = (await other_browser.get("/api/me")).json()
    await other_browser.aclose()
    assert changed.status_code == 200
    assert here["signed_in"] is True
    assert there["signed_in"] is False


async def test_the_page_gets_the_public_turnstile_key_only(email_web: EmailWeb) -> None:
    me = (await email_web.web.browser.get("/api/me")).json()
    assert "turnstile_site_key" in me
    assert not any("secret" in key for key in me)


async def test_connecting_telegram_lets_the_email_sign_up_in(email_web: EmailWeb) -> None:
    await email_web.sign_in()
    await email_web.web.accept_agreement()
    link = await email_web.web.browser.post(
        "/api/account/telegram", headers=email_web.web.change_headers()
    )
    token = link.json()["url"].removeprefix("https://t.me/ava_test_bot?start=connect_")
    await _bot_confirms(email_web, token, telegram_user_id=5151)
    me = (await email_web.web.browser.get("/api/me")).json()
    assert link.json()["minutes"] == 5
    assert me["has_telegram"] is True
    assert me["status"] == "approved"


async def _bot_confirms(email_web: EmailWeb, token: str, telegram_user_id: int) -> None:
    """What bot/connect_chat.py sends Ava when the person opens the link and taps Connect."""
    who = {"token": token, "telegram_user_id": telegram_user_id}
    ava = email_web.web.ava
    await ava.post("/v1/chat-connect/claim", json=who, headers=headers())
    confirm = {**who, "approve": True, "display_name": "Rina"}
    await ava.post("/v1/chat-connect/confirm", json=confirm, headers=headers())
