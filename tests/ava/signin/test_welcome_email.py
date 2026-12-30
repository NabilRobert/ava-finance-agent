"""The welcome email after a web sign-up (D99): sent once, when accepting opens the account
and after that is committed, in the page's language and theme; never for an added email or
an account another tab opened; and a refused or failed send leaves the account open."""

import asyncio
import logging
import time
from collections.abc import AsyncGenerator
from dataclasses import dataclass, field
from pathlib import Path

import httpx
import pytest
from sqlalchemy import func, select

from ava.agreement import CURRENT_VERSION
from ava.content.account_tables import account_emails
from ava.content.sheet_tables import DEFAULT_THEME, SheetTheme
from ava.signin.email_sender import (
    CodeEmail,
    EmailSender,
    FakeEmailSender,
    PlanEmail,
    WelcomeEmail,
)

from ...conftest import Databases
from ...support.ava_client import headers
from ...support.email_people import add_email_by_code
from ...support.web_harness import ava_http
from ...support.whatsapp_people import ready_person

NEWCOMER = "dewi@example.com"
WHATSAPP_NUMBER = "6281234567890"

# One proof time for every accept, as the web sends its session's start each time. A fresh
# time per call could fall in the second after the account opened, and Ava rightly refuses
# a proof newer than the account (410), which made a retried accept flake.
PROVEN_AT = int(time.time())


async def _accept(
    client: httpx.AsyncClient, style: str | None = "dun", language: str = "id"
) -> httpx.Response:
    body: dict[str, str | int] = {
        "email": NEWCOMER,
        "agreement_version": CURRENT_VERSION,
        "language": language,
        "proven_at": PROVEN_AT,
    }
    if style is not None:
        body["style"] = style
    return await client.post("/v1/email-signups", json=body, headers=headers())


@pytest.fixture
async def sender() -> FakeEmailSender:
    return FakeEmailSender()


@pytest.fixture(autouse=True)
def whatsapp_off(monkeypatch: pytest.MonkeyPatch) -> None:
    """No WhatsApp number unless a test sets one, whatever a developer's shell has."""
    monkeypatch.delenv("AVA_WHATSAPP_NUMBER", raising=False)


@pytest.fixture
async def ava(
    databases: Databases, tmp_path: Path, sender: FakeEmailSender
) -> AsyncGenerator[httpx.AsyncClient]:
    async with ava_http(databases, tmp_path, email_sender=sender, is_web_signup_on=True) as http:
        yield http


async def test_opening_an_account_sends_one_welcome_in_the_pages_look(
    ava: httpx.AsyncClient, sender: FakeEmailSender
) -> None:
    assert (await _accept(ava)).status_code == 200
    assert sender.welcomed == [WelcomeEmail(NEWCOMER, "id", SheetTheme.DUN, is_whatsapp_on=False)]


async def test_a_retried_accept_sends_no_second_welcome(
    ava: httpx.AsyncClient, sender: FakeEmailSender
) -> None:
    await _accept(ava)
    assert (await _accept(ava)).status_code == 200  # signs into the account it opened
    assert len(sender.welcomed) == 1


async def test_a_double_clicked_accept_sends_one_welcome(
    ava: httpx.AsyncClient, sender: FakeEmailSender
) -> None:
    first, second = await asyncio.gather(_accept(ava), _accept(ava))
    assert first.json()["user_id"] == second.json()["user_id"]
    assert len(sender.welcomed) == 1


async def test_an_unknown_or_missing_theme_gets_the_default(
    ava: httpx.AsyncClient, sender: FakeEmailSender
) -> None:
    await _accept(ava, style=None)
    assert sender.welcomed[0].theme == DEFAULT_THEME


async def test_adding_an_email_to_an_account_sends_no_welcome(
    databases: Databases, ava: httpx.AsyncClient, sender: FakeEmailSender
) -> None:
    user_id = await ready_person(databases.app)
    await add_email_by_code(ava, sender, user_id, NEWCOMER)
    assert sender.welcomed == []


async def test_a_proof_refused_for_an_older_account_sends_no_welcome(
    databases: Databases, ava: httpx.AsyncClient, sender: FakeEmailSender
) -> None:
    user_id = await ready_person(databases.app)
    await add_email_by_code(ava, sender, user_id, NEWCOMER)
    assert (await _accept(ava)).status_code == 410
    assert sender.welcomed == []


async def test_a_refused_welcome_leaves_the_account_open(
    ava: httpx.AsyncClient, sender: FakeEmailSender, caplog: pytest.LogCaptureFixture
) -> None:
    sender.is_refusing = True  # Resend's quota is spent
    with caplog.at_level(logging.WARNING, logger="ava.api.email_signup"):
        opened = await _accept(ava)
    assert opened.status_code == 200
    assert opened.json()["status"] == "pending"
    assert "welcome email wasn't sent" in caplog.text
    assert NEWCOMER not in caplog.text  # the log never names the address


async def test_the_welcome_names_whatsapp_only_while_it_is_on(
    databases: Databases, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("AVA_WHATSAPP_NUMBER", WHATSAPP_NUMBER)  # as tests/web/test_web_whatsapp.py
    sender = FakeEmailSender()
    async with ava_http(databases, tmp_path, email_sender=sender, is_web_signup_on=True) as ava:
        await _accept(ava)
    assert sender.welcomed[0].is_whatsapp_on is True


@dataclass
class CommitProbe:
    """A sender that looks, from its own connection, for the account it is welcoming."""

    databases: Databases
    found_committed: list[int] = field(default_factory=list[int])

    async def send_code(self, email: CodeEmail) -> None:
        """Not used here: accepting sends no code."""

    async def send_welcome(self, email: WelcomeEmail) -> None:
        async with self.databases.owner.connect() as connection:
            query = select(func.count()).where(account_emails.c.email == email.to)
            self.found_committed.append(await connection.scalar(query) or 0)

    async def send_plan(self, email: PlanEmail) -> bool:
        raise NotImplementedError("Not used here: accepting sends no plan email")


async def test_the_welcome_goes_only_after_the_account_is_committed(
    databases: Databases, tmp_path: Path
) -> None:
    probe = CommitProbe(databases)
    sender: EmailSender = probe
    async with ava_http(databases, tmp_path, email_sender=sender, is_web_signup_on=True) as ava:
        await _accept(ava)
    assert probe.found_committed == [1]


@dataclass
class BrokenSender:
    """A sender with a bug: its welcome send raises something other than SendingRefused."""

    async def send_code(self, email: CodeEmail) -> None:
        """Not used here: accepting sends no code."""

    async def send_welcome(self, email: WelcomeEmail) -> None:
        raise RuntimeError(f"unexpected reply for {email.to}")

    async def send_plan(self, email: PlanEmail) -> bool:
        raise NotImplementedError("Not used here: accepting sends no plan email")


async def test_a_welcome_that_fails_unexpectedly_leaves_the_account_open(
    databases: Databases, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    sender: EmailSender = BrokenSender()
    async with ava_http(databases, tmp_path, email_sender=sender, is_web_signup_on=True) as ava:
        with caplog.at_level(logging.ERROR, logger="ava.api.email_signup"):
            opened = await _accept(ava)
        signed_in_again = await _accept(ava)  # the account is there, and the app still answers
    assert opened.status_code == 200
    assert signed_in_again.json()["user_id"] == opened.json()["user_id"]
    assert "welcome email wasn't sent" in caplog.text
    assert NEWCOMER not in caplog.text  # neither the log nor the error's message
