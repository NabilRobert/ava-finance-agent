"""Opening an account by email through Ava's routes (D94), only while WEB_SIGNUP_ON is on:
every inbox is sent its code, a right code for an inbox on no account creates nobody yet,
and accepting the agreement opens a pending account with the acceptance and the email
clause. Off, the sign-up route doesn't exist (email opens no account, D92)."""

import asyncio
import time
import uuid
from collections.abc import AsyncGenerator
from dataclasses import dataclass
from pathlib import Path

import httpx
import pytest
from sqlalchemy import Select, func, select

from ava.agreement import CURRENT_VERSION
from ava.content.account_tables import account_emails
from ava.content.agreement_tables import agreement_acceptances
from ava.content.asset_tables import feature_choices
from ava.content.tables import users
from ava.metadata.vocabulary import Feature
from ava.signin.email_sender import FakeEmailSender
from ava.signin.email_terms import NOTICE_VERSION
from tests.conftest import Databases
from tests.support.ava_client import headers
from tests.support.email_people import add_email_by_code
from tests.support.web_harness import ava_http
from tests.support.whatsapp_people import ready_person

NEWCOMER = "Dewi.Lestari@Example.com"  # as typed; the domain is lower-cased
CHECKED = "Dewi.Lestari@example.com"  # as Ava keeps it


@dataclass
class SignUp:
    """Ava with web sign-up on or off, and the fake sender that shows what was mailed."""

    client: httpx.AsyncClient
    sender: FakeEmailSender
    databases: Databases

    async def ask_code(self, email: str = NEWCOMER) -> httpx.Response:
        return await self.client.post("/v1/email-codes", json={"email": email}, headers=headers())

    async def redeem(self, email: str = NEWCOMER) -> httpx.Response:
        body = {"email": email, "code": self.sender.last_code_to(CHECKED)}
        return await self.client.post("/v1/email-codes/redeem", json=body, headers=headers())

    async def accept(
        self, version: int = CURRENT_VERSION, proven_at: int | None = None
    ) -> httpx.Response:
        """`proven_at` defaults to now: the code proved the inbox a moment ago."""
        body = {
            "email": CHECKED,
            "agreement_version": version,
            "language": "en",
            "proven_at": proven_at or int(time.time()),
        }
        return await self.client.post("/v1/email-signups", json=body, headers=headers())

    async def count(self, query: Select[int]) -> int:
        async with self.databases.owner.connect() as connection:
            return await connection.scalar(query) or 0

    async def people(self) -> int:
        return await self.count(select(func.count()).select_from(users))


async def _sign_up_ava(
    databases: Databases, tmp_path: Path, *, is_on: bool
) -> AsyncGenerator[SignUp]:
    sender = FakeEmailSender()
    async with ava_http(databases, tmp_path, email_sender=sender, is_web_signup_on=is_on) as ava:
        yield SignUp(ava, sender, databases)


@pytest.fixture
async def on(databases: Databases, tmp_path: Path) -> AsyncGenerator[SignUp]:
    async for sign_up in _sign_up_ava(databases, tmp_path, is_on=True):
        yield sign_up


@pytest.fixture
async def off(databases: Databases, tmp_path: Path) -> AsyncGenerator[SignUp]:
    async for sign_up in _sign_up_ava(databases, tmp_path, is_on=False):
        yield sign_up


async def test_off_an_inbox_on_no_account_is_sent_nothing(off: SignUp) -> None:
    assert (await off.ask_code()).status_code == 202
    assert off.sender.sent == []


async def test_off_the_sign_up_route_does_not_exist(off: SignUp) -> None:
    before = await off.people()
    assert (await off.accept()).status_code == 404
    assert await off.people() == before


async def test_on_an_inbox_on_no_account_is_sent_its_code(on: SignUp) -> None:
    answer = await on.ask_code()
    assert answer.status_code == 202
    assert [email.to for email in on.sender.sent] == [CHECKED]


async def test_on_a_right_code_for_a_new_inbox_proves_it_and_creates_nobody(on: SignUp) -> None:
    before = await on.people()
    await on.ask_code()
    proven = await on.redeem()
    assert proven.status_code == 200
    assert proven.json() == {"status": "unregistered", "email": CHECKED}
    assert await on.people() == before


async def test_accepting_opens_a_pending_account_with_its_email_and_both_acceptances(
    on: SignUp,
) -> None:
    signed_up = await on.accept()
    assert signed_up.status_code == 200
    body = signed_up.json()
    assert (body["status"], body["telegram_user_id"]) == ("pending", None)
    user_id = uuid.UUID(body["user_id"])
    owned_by = account_emails.c.user_id == user_id
    assert await on.count(select(func.count()).where(owned_by)) == 1
    acceptance = (agreement_acceptances.c.user_id == user_id) & (
        agreement_acceptances.c.version == CURRENT_VERSION
    )
    assert await on.count(select(func.count()).where(acceptance)) == 1
    clause = (
        (feature_choices.c.user_id == user_id)
        & (feature_choices.c.feature == Feature.EMAIL)
        & (feature_choices.c.notice_version == NOTICE_VERSION)
        & feature_choices.c.is_on
    )
    assert await on.count(select(func.count()).where(clause)) == 1


async def test_an_old_agreement_version_opens_nothing(on: SignUp) -> None:
    before = await on.people()
    assert (await on.accept(version=CURRENT_VERSION - 1)).status_code == 409
    assert await on.people() == before


async def test_a_proof_cannot_sign_into_an_account_older_than_it(on: SignUp) -> None:
    """Bug 85: the inbox's account was there before the code proved it, so the proof reads
    like a used code; a new code signs into it the usual way."""
    user_id = await ready_person(on.databases.app)
    await add_email_by_code(on.client, on.sender, user_id, CHECKED)
    before = await on.people()
    refused = await on.accept(proven_at=int(time.time()) + 1)
    assert refused.status_code == 410
    assert await on.people() == before


async def test_a_proof_cannot_sign_in_after_sign_out_everywhere(on: SignUp) -> None:
    """Bug 85: a copied newcomer cookie, replayed after "sign out everywhere", opens nothing."""
    proven_at = int(time.time())
    opened = await on.accept(proven_at=proven_at)
    user_id = opened.json()["user_id"]
    await on.client.post(f"/v1/people/{user_id}/sessions/end", headers=headers())
    replayed = await on.accept(proven_at=proven_at)
    assert replayed.status_code == 410


async def test_two_tabs_accepting_at_once_open_one_account(on: SignUp) -> None:
    before = await on.people()
    first, second = await asyncio.gather(on.accept(), on.accept())
    assert first.json()["user_id"] == second.json()["user_id"]
    assert await on.people() == before + 1


async def test_on_a_refused_code_stays_counted_for_a_new_inbox(on: SignUp) -> None:
    """Bug 80 with sign-up on: a fourth code in 15 minutes is refused for a new inbox too."""
    answers = [(await on.ask_code()).status_code for _ in range(4)]
    assert answers == [202, 202, 202, 429]
