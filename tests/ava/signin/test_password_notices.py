"""Password notices (D92): a reset or an Account change is owed to a WhatsApp-only person
until their next reply, Telegram people get nothing kept, and "Not me" ends every session
and removes the password while the email stays."""

import uuid
from collections.abc import AsyncGenerator
from dataclasses import dataclass
from datetime import UTC, datetime

import httpx
import pytest
from sqlalchemy import select

from ava.content.account_tables import account_emails
from ava.content.tables import users
from ava.signin.email_sender import FakeEmailSender
from ava.signin.password_notices import mark_password_notice_told, owed_password_notice

from ...conftest import Databases
from ...support.ava_client import ava_client, headers
from ...support.email_people import add_email_by_code
from ...support.whatsapp_people import connected_person, ready_person

RINA = "rina@example.com"
PASSWORD = "kopi susu tiap pagi"  # noqa: S105 (test passwords)
NEW = "teh manis tiap sore"


@dataclass
class Person:
    """Someone with an email and a password, and Ava's routes for them."""

    client: httpx.AsyncClient
    sender: FakeEmailSender
    databases: Databases
    user_id: uuid.UUID

    async def change_password(self, password: str = NEW) -> httpx.Response:
        path = f"/v1/people/{self.user_id}/password"
        return await self.client.put(path, json={"password": password}, headers=headers())

    async def reset_password(self) -> httpx.Response:
        await self.client.post("/v1/email-codes", json={"email": RINA}, headers=headers())
        body = {"email": RINA, "code": self.sender.last_code_to(RINA), "password": NEW}
        return await self.client.post("/v1/password-resets", json=body, headers=headers())

    async def say_not_me(self) -> httpx.Response:
        path = f"/v1/people/{self.user_id}/password/not-me"
        return await self.client.post(path, headers=headers())

    async def take_notice(self) -> datetime | None:
        """Read and, as a reply that went, marked told."""
        async with self.databases.app.begin() as connection:
            owed = await owed_password_notice(connection, self.user_id)
            if owed is not None:
                await mark_password_notice_told(connection, self.user_id, owed)
            return owed


async def _person(databases: Databases, user_id: uuid.UUID) -> AsyncGenerator[Person]:
    sender = FakeEmailSender()
    async with ava_client(databases.app, email_sender=sender) as client:
        person = Person(client, sender, databases, user_id)
        await add_email_by_code(client, sender, user_id, RINA)
        await person.change_password(PASSWORD)
        await person.take_notice()  # setting the first one is not what these tests tell
        yield person


@pytest.fixture
async def on_whatsapp(databases: Databases) -> AsyncGenerator[Person]:
    user_id, _ = await connected_person(databases.app, telegram_user_id=None)
    async for person in _person(databases, user_id):
        yield person


@pytest.fixture
async def on_telegram(databases: Databases) -> AsyncGenerator[Person]:
    async for person in _person(databases, await ready_person(databases.app)):
        yield person


async def test_a_reset_is_owed_to_a_whatsapp_only_person_once(on_whatsapp: Person) -> None:
    before = datetime.now(UTC)
    await on_whatsapp.reset_password()
    owed = await on_whatsapp.take_notice()
    assert owed is not None and owed >= before
    assert await on_whatsapp.take_notice() is None  # handed over once


async def test_an_account_change_is_owed_to_a_whatsapp_only_person(on_whatsapp: Person) -> None:
    await on_whatsapp.change_password()
    assert await on_whatsapp.take_notice() is not None


async def test_nothing_is_kept_for_a_telegram_person(on_telegram: Person) -> None:
    await on_telegram.reset_password()
    assert await on_telegram.take_notice() is None  # the web tells their Telegram at once


async def test_not_me_ends_sessions_and_removes_the_password(on_telegram: Person) -> None:
    answer = await on_telegram.say_not_me()
    async with on_telegram.databases.owner.connect() as connection:
        row = (
            await connection.execute(
                select(
                    account_emails.c.email,
                    account_emails.c.password_hash,
                    users.c.sessions_valid_after,
                )
                .join(users, users.c.user_id == account_emails.c.user_id)
                .where(account_emails.c.user_id == on_telegram.user_id)
            )
        ).one()
    assert answer.status_code == 200
    assert (row.email, row.password_hash) == (RINA, None)  # the email stays for a code
    assert row.sessions_valid_after is not None
    assert answer.json()["session_from"] == int(row.sessions_valid_after.timestamp())


async def test_after_not_me_the_password_fails_and_a_code_still_signs_in(
    on_telegram: Person,
) -> None:
    await on_telegram.say_not_me()
    body = {"email": RINA, "password": PASSWORD}
    by_password = await on_telegram.client.post("/v1/password-signin", json=body, headers=headers())
    await on_telegram.client.post("/v1/email-codes", json={"email": RINA}, headers=headers())
    code = {"email": RINA, "code": on_telegram.sender.last_code_to(RINA)}
    by_code = await on_telegram.client.post("/v1/email-codes/redeem", json=code, headers=headers())
    assert (by_password.status_code, by_code.status_code) == (401, 200)


async def test_not_me_drops_an_owed_notice(on_whatsapp: Person) -> None:
    await on_whatsapp.reset_password()
    await on_whatsapp.say_not_me()
    assert await on_whatsapp.take_notice() is None


async def test_not_me_for_nobody_is_404(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        answer = await client.post(f"/v1/people/{uuid.uuid4()}/password/not-me", headers=headers())
    assert answer.status_code == 404
