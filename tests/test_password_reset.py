"""Forgot password through Ava's routes (D92): the inbox's sign-in code sets a new password,
ends every web session and signs in; an inbox on no account can't tell, gets nothing and
creates nothing; and a password always needs an email, so it can always be reset."""

import uuid
from collections.abc import AsyncGenerator
from dataclasses import dataclass

import httpx
import pytest
from sqlalchemy import Table, func, select

from ava.content.account_tables import account_emails
from ava.content.tables import users
from ava.signin import email_codes
from ava.signin.email_sender import FakeEmailSender
from tests.conftest import Databases
from tests.support.ava_client import ava_client, headers
from tests.support.email_people import add_email_by_code
from tests.support.whatsapp_people import ready_person

RINA = "rina@example.com"
STRANGER = "nobody@example.com"
OLD = "kopi susu tiap pagi"
NEW = "teh manis tiap sore"
GUESSED = "123456"


@dataclass
class Reset:
    """Rina's account with an email and a password, and the forgot-password routes."""

    client: httpx.AsyncClient
    sender: FakeEmailSender
    databases: Databases
    user_id: uuid.UUID

    async def ask_code(self, email: str = RINA) -> httpx.Response:
        return await self.client.post("/v1/email-codes", json={"email": email}, headers=headers())

    async def reset(self, code: str, password: str = NEW, email: str = RINA) -> httpx.Response:
        body = {"email": email, "code": code, "password": password}
        return await self.client.post("/v1/password-resets", json=body, headers=headers())

    async def sign_in(self, password: str) -> httpx.Response:
        body = {"email": RINA, "password": password}
        return await self.client.post("/v1/password-signin", json=body, headers=headers())

    async def count(self, table: Table) -> int:
        async with self.databases.owner.connect() as connection:
            return await connection.scalar(select(func.count()).select_from(table)) or 0


@pytest.fixture
async def account(databases: Databases) -> AsyncGenerator[Reset]:
    """Rina on Telegram, with her email added and an old password set."""
    sender = FakeEmailSender()
    user_id = await ready_person(databases.app)
    async with ava_client(databases.app, email_sender=sender) as client:
        await add_email_by_code(client, sender, user_id, RINA)
        path = f"/v1/people/{user_id}/password"
        await client.put(path, json={"password": OLD}, headers=headers())
        yield Reset(client, sender, databases, user_id)


async def test_a_reset_sets_the_new_password_and_the_old_one_fails(account: Reset) -> None:
    await account.ask_code()
    reset = await account.reset(account.sender.last_code_to(RINA))
    assert reset.status_code == 200
    assert reset.json()["user_id"] == str(account.user_id)
    assert (await account.sign_in(OLD)).status_code == 401
    assert (await account.sign_in(NEW)).status_code == 200


async def test_a_reset_ends_every_web_session(account: Reset) -> None:
    await account.ask_code()
    reset = await account.reset(account.sender.last_code_to(RINA))
    async with account.databases.owner.connect() as connection:
        valid_after = await connection.scalar(
            select(users.c.sessions_valid_after).where(users.c.user_id == account.user_id)
        )
    assert valid_after is not None
    assert reset.json()["session_from"] == int(valid_after.timestamp())


async def test_a_reset_for_an_unknown_inbox_creates_nothing(
    account: Reset, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Its code is never sent, so only a guess could be right: it reads like a used code."""

    def always_the_guess(digits: int) -> str:
        return GUESSED[:digits]

    monkeypatch.setattr(email_codes, "random_code", always_the_guess)
    people, emails = await account.count(users), await account.count(account_emails)
    account.sender.sent.clear()
    asked = await account.ask_code(STRANGER)
    guessed = await account.reset(GUESSED, email=STRANGER)
    assert (asked.status_code, guessed.status_code) == (202, 410)
    assert account.sender.sent == []
    assert (await account.count(users), await account.count(account_emails)) == (people, emails)


async def test_a_short_new_password_is_refused_and_the_code_still_works(account: Reset) -> None:
    await account.ask_code()
    code = account.sender.last_code_to(RINA)
    short = await account.reset(code, "123456789")
    assert short.status_code == 422
    assert (await account.reset(code)).status_code == 200


async def test_a_password_without_an_email_is_refused(databases: Databases) -> None:
    user_id = await ready_person(databases.app)  # Telegram only
    async with ava_client(databases.app) as client:
        path = f"/v1/people/{user_id}/password"
        refused = await client.put(path, json={"password": NEW}, headers=headers())
    assert refused.status_code == 409
