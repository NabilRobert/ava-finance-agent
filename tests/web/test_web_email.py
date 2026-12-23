"""Email sign-in on the web back end (D74, D92): Turnstile before a code, a session from the
code for an existing account and nothing for an unknown email, and the password change that
keeps this browser signed in while the others are signed out.
"""

from collections.abc import AsyncGenerator
from pathlib import Path

import httpx
import pytest

from ava.content.sheet_tables import SheetTheme
from ava.metadata.vocabulary import ApprovalStatus
from ava.signin.email_sender import FakeEmailSender

from ..conftest import Databases
from ..support.ava_client import headers
from ..support.web_harness import Web, ava_http, web_for
from ..support.whatsapp_people import add_email, ready_person, set_status

RINA = "rina@example.com"
STRANGER = "nobody@example.com"
WAITING = "waiting@example.com"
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
    """Rina's Telegram account, with her email already added (D92: email opens none)."""
    await add_email(databases.app, await ready_person(databases.app), RINA)
    sender = FakeEmailSender()
    async with (
        ava_http(databases, tmp_path, email_sender=sender) as ava,
        web_for(ava, is_email_signin_on=True) as web,
    ):
        yield EmailWeb(web, sender)


async def _refusing_turnstile(_token: str, _visitor: str | None) -> bool:
    return False


async def test_a_code_signs_into_the_existing_account(email_web: EmailWeb) -> None:
    signed_in = await email_web.sign_in()
    me = (await email_web.web.browser.get("/api/me")).json()
    assert "is_new" not in signed_in.json()
    assert me["signed_in"] is True
    assert me["needs_agreement"] is False
    assert me["has_telegram"] is True
    assert me["is_admin"] is False


async def test_the_pages_theme_reaches_the_code_email(email_web: EmailWeb) -> None:
    """D96: the page sends its theme with the code request, and the web passes it on."""
    body = {"email": RINA, "style": "mot", "turnstile_token": "token-from-the-widget"}
    await email_web.web.browser.post("/api/login/email/code", json=body, headers=FROM_AVA)
    assert email_web.sender.sent[-1].theme == SheetTheme.MOT


async def test_an_unknown_email_signs_nobody_in(email_web: EmailWeb) -> None:
    known = await email_web.ask_code()
    unknown = await email_web.ask_code(STRANGER)
    me = (await email_web.web.browser.get("/api/me")).json()
    assert (known.status_code, known.json()) == (unknown.status_code, unknown.json())
    assert [email.to for email in email_web.sender.sent] == [RINA]
    assert me["signed_in"] is False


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


async def test_connecting_telegram_lets_an_email_only_account_in(
    databases: Databases, tmp_path: Path
) -> None:
    """An account opened by email before D92 is still waiting for a chat: the code signs
    it in, and Connect Telegram lets it in."""
    user_id = await ready_person(databases.app, telegram_user_id=None)
    await set_status(databases.app, user_id, ApprovalStatus.PENDING)
    await add_email(databases.app, user_id, WAITING)
    sender = FakeEmailSender()
    async with (
        ava_http(databases, tmp_path, email_sender=sender) as ava,
        web_for(ava, is_email_signin_on=True) as web,
    ):
        email_web = EmailWeb(web, sender)
        await email_web.sign_in(WAITING)
        link = await web.browser.post("/api/account/telegram", headers=web.change_headers())
        token = link.json()["url"].removeprefix("https://t.me/ava_test_bot?start=connect_")
        await _bot_confirms(email_web, token, telegram_user_id=5151)
        me = (await web.browser.get("/api/me")).json()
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
