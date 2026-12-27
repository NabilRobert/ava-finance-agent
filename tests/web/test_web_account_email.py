"""An existing account's email on the web back end (D92): Turnstile and the clause before the
add-email code, the code saves the address, removing it or forgetting the password keeps
this browser signed in while the others are signed out, and a password needs an email."""

from collections.abc import AsyncGenerator
from dataclasses import dataclass
from pathlib import Path

import httpx
import pytest

from ava.signin.email_sender import FakeEmailSender
from ava.signin.email_terms import NOTICE_VERSION
from bot.signin import NotMeEmail, NotMePassword

from ..conftest import Databases
from ..support.web_harness import Web, ava_http, web_for
from ..support.whatsapp_people import TELEGRAM_ID, ready_person

RINA = "rina@example.com"
NEW_PASSWORD = "teh manis tiap sore"  # noqa: S105 (a test password)
FROM_AVA = {"X-Requested-With": "ava"}


@dataclass
class AccountPage:
    """Rina signed in on the web with Telegram, and the routes Account's email row calls."""

    web: Web
    sender: FakeEmailSender

    async def ask_code(self, version: int = NOTICE_VERSION) -> httpx.Response:
        body = {"email": RINA, "turnstile_token": "token", "accepted_notice_version": version}
        return await self.web.browser.post(
            "/api/account/email/code", json=body, headers=self.web.change_headers()
        )

    async def add(self) -> httpx.Response:
        await self.ask_code()
        body = {
            "email": RINA,
            "code": self.sender.last_code_to(RINA),
            "accepted_notice_version": NOTICE_VERSION,
        }
        return await self.web.browser.post(
            "/api/account/email", json=body, headers=self.web.change_headers()
        )

    async def ways(self) -> dict[str, object]:
        return (await self.web.browser.get("/api/account/sign-in-ways")).json()


@pytest.fixture
async def page(databases: Databases, tmp_path: Path) -> AsyncGenerator[AccountPage]:
    await ready_person(databases.app)
    sender = FakeEmailSender()
    async with (
        ava_http(databases, tmp_path, email_sender=sender) as ava,
        web_for(ava, is_email_signin_on=True) as web,
    ):
        await web.sign_in(TELEGRAM_ID)
        yield AccountPage(web, sender)


async def test_a_telegram_person_adds_an_email_by_code(page: AccountPage) -> None:
    added = await page.add()
    assert added.status_code == 200
    assert (await page.ways())["email"] == RINA


async def test_an_email_added_is_told_on_telegram_with_its_own_not_me(page: AccountPage) -> None:
    """Bug 138b: nobody heard of an email an intruder added."""
    await page.add()
    telegram_user_id, text, buttons = page.web.told_with_buttons[-1]
    assert telegram_user_id == TELEGRAM_ID
    assert text.startswith("Email baru ditambahkan ke akun Yosan kamu di web")  # Rina's Indonesian
    assert buttons.inline_keyboard[0][0].callback_data == NotMeEmail().pack()


async def test_an_older_clause_sends_no_code(page: AccountPage) -> None:
    refused = await page.ask_code(NOTICE_VERSION - 1)
    assert refused.status_code == 409
    assert page.sender.sent == []


async def test_adding_needs_the_csrf_token(page: AccountPage) -> None:
    body = {"email": RINA, "turnstile_token": "token", "accepted_notice_version": NOTICE_VERSION}
    refused = await page.web.browser.post("/api/account/email/code", json=body)
    assert refused.status_code == 403
    assert page.sender.sent == []


async def test_removing_keeps_this_browser_and_signs_out_the_others(page: AccountPage) -> None:
    await page.add()
    other_browser = page.web.copied_browser()
    removed = await page.web.browser.delete("/api/account/email", headers=page.web.change_headers())
    page.web.csrf_token = removed.json()["csrf_token"]
    here = (await page.web.browser.get("/api/me")).json()
    there = (await other_browser.get("/api/me")).json()
    await other_browser.aclose()
    assert removed.status_code == 200
    assert (here["signed_in"], there["signed_in"]) == (True, False)
    assert (await page.ways())["email"] is None


async def test_forgot_password_keeps_this_browser_signs_out_others_and_tells_telegram(
    page: AccountPage,
) -> None:
    await page.add()
    other_browser = page.web.copied_browser()
    asked = await page.web.browser.post(
        "/api/login/email/code", json={"email": RINA, "turnstile_token": "token"}, headers=FROM_AVA
    )
    body = {"email": RINA, "code": page.sender.last_code_to(RINA), "password": NEW_PASSWORD}
    reset = await page.web.browser.post("/api/login/password-reset", json=body, headers=FROM_AVA)
    here = (await page.web.browser.get("/api/me")).json()
    there = (await other_browser.get("/api/me")).json()
    await other_browser.aclose()
    assert (asked.status_code, reset.status_code) == (202, 200)
    assert (here["signed_in"], there["signed_in"]) == (True, False)
    told = page.web.told_with_buttons[-1]
    assert told[0] == TELEGRAM_ID
    assert told[1].startswith("Kata sandi Yosan kamu diganti di web")  # Rina's Indonesian
    assert told[2].inline_keyboard[0][0].callback_data == NotMePassword().pack()


async def test_a_password_needs_an_email_on_the_server(page: AccountPage) -> None:
    refused = await page.web.browser.put(
        "/api/account/password", json={"password": NEW_PASSWORD}, headers=page.web.change_headers()
    )
    assert refused.status_code == 409


async def test_a_password_set_on_account_is_told_with_the_password_not_me(
    page: AccountPage,
) -> None:
    await page.add()
    changed = await page.web.browser.put(
        "/api/account/password", json={"password": NEW_PASSWORD}, headers=page.web.change_headers()
    )
    telegram_user_id, text, buttons = page.web.told_with_buttons[-1]
    assert changed.status_code == 200
    assert telegram_user_id == TELEGRAM_ID
    assert text.startswith("Kata sandi Yosan kamu diganti di web")
    assert buttons.inline_keyboard[0][0].callback_data == NotMePassword().pack()
