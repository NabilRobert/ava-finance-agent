"""An email asked for from a page in a language Yosan doesn't offer now (D154) goes in the
fallback, and an account it opens keeps the fallback (bug 204): a tab opened before Japanese
went off sent "ja", and got a Japanese code and an account saved as Japanese. With Japanese
on, a Japanese page still gets Japanese."""

import time
from collections.abc import AsyncGenerator
from dataclasses import dataclass
from pathlib import Path

import httpx
import pytest
from sqlalchemy import select

from ava.agreement import CURRENT_VERSION
from ava.content.tables import users
from ava.signin.email_sender import FakeEmailSender

from ...conftest import Databases
from ...support.ava_client import headers
from ...support.web_harness import ava_http

NEWCOMER = "rina.putri@example.com"


@dataclass
class EmailAva:
    client: httpx.AsyncClient
    sender: FakeEmailSender
    databases: Databases

    async def ask_code(self, language: str) -> None:
        body = {"email": NEWCOMER, "language": language}
        answered = await self.client.post("/v1/email-codes", json=body, headers=headers())
        assert answered.status_code == 202  # accepted: the code is sent after the answer

    async def sign_up(self, language: str) -> str:
        """The language the new account was saved in."""
        body = {
            "email": NEWCOMER,
            "agreement_version": CURRENT_VERSION,
            "language": language,
            "proven_at": int(time.time()),
        }
        signed_up = await self.client.post("/v1/email-signups", json=body, headers=headers())
        assert signed_up.status_code == 200
        async with self.databases.owner.connect() as connection:
            saved = await connection.scalar(
                select(users.c.language).where(users.c.user_id == signed_up.json()["user_id"])
            )
        return str(saved)


@pytest.fixture
async def ava(databases: Databases, tmp_path: Path) -> AsyncGenerator[EmailAva]:
    sender = FakeEmailSender()
    async with ava_http(databases, tmp_path, email_sender=sender, is_web_signup_on=True) as client:
        yield EmailAva(client, sender, databases)


async def test_a_code_asked_for_in_japanese_while_it_is_off_comes_in_english(ava: EmailAva) -> None:
    await ava.ask_code("ja")
    assert ava.sender.sent[-1].language == "en"


async def test_an_account_opened_from_a_japanese_page_while_it_is_off_is_english(
    ava: EmailAva,
) -> None:
    assert await ava.sign_up("ja") == "en"
    assert ava.sender.welcomed[-1].language == "en"


@pytest.mark.usefixtures("japanese_on")
async def test_with_japanese_on_a_japanese_page_gets_japanese(ava: EmailAva) -> None:
    await ava.ask_code("ja")
    assert ava.sender.sent[-1].language == "ja"
    assert await ava.sign_up("ja") == "ja"
