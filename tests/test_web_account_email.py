"""Adding and removing an existing account's email on the web back end (D92): Turnstile and
the clause before the code, the code saves the address, and removing it keeps this browser
signed in while the others are signed out."""

from collections.abc import AsyncGenerator
from dataclasses import dataclass
from pathlib import Path

import httpx
import pytest

from ava.email_sender import FakeEmailSender
from ava.email_terms import NOTICE_VERSION
from tests.conftest import Databases
from tests.web_harness import Web, ava_http, web_for
from tests.whatsapp_people import TELEGRAM_ID, ready_person

RINA = "rina@example.com"


@dataclass
class AccountPage:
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
