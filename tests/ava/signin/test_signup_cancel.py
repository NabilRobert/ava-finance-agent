"""Cancel sign-up (bug 111): a web sign-up with no chat yet can be cancelled from its page.
Its address is free at once, its connect links and sessions end, and the next daily purge
deletes it; any other account answers 409 and keeps everything."""

import uuid
from collections.abc import AsyncGenerator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import select

from ava.content.account_tables import account_emails
from ava.content.tables import users
from ava.deletion.retention import purge_expired
from ava.metadata.vocabulary import ApprovalStatus

from ...conftest import Databases
from ...support.ava_client import ava_client, headers
from ...support.whatsapp_people import (
    add_email,
    connect_directly,
    ready_person,
    set_status,
)

NEWCOMER = "newcomer@example.com"
TELEGRAM_ID = 5150


@dataclass
class SignUps:
    client: httpx.AsyncClient
    databases: Databases

    async def pending(self, email: str | None = NEWCOMER, has_accepted: bool = True) -> uuid.UUID:
        """A web sign-up waiting on Connect Telegram: pending, no chat, its email kept."""
        user_id = await ready_person(
            self.databases.app, telegram_user_id=None, username=None, has_accepted=has_accepted
        )
        await set_status(self.databases.app, user_id, ApprovalStatus.PENDING)
        if email is not None:
            await add_email(self.databases.app, user_id, email)
        return user_id

    async def cancel(self, user_id: uuid.UUID) -> httpx.Response:
        return await self.client.delete(f"/v1/people/{user_id}/signup", headers=headers())

    async def email_of(self, user_id: uuid.UUID) -> str | None:
        async with self.databases.owner.connect() as connection:
            return await connection.scalar(
                select(account_emails.c.email).where(account_emails.c.user_id == user_id)
            )

    async def row(self, user_id: uuid.UUID) -> tuple[datetime | None, datetime | None] | None:
        """(signup_cancelled_at, sessions_valid_after), or None once the row is gone."""
        async with self.databases.owner.connect() as connection:
            found = await connection.execute(
                select(users.c.signup_cancelled_at, users.c.sessions_valid_after).where(
                    users.c.user_id == user_id
                )
            )
            row = found.one_or_none()
        return None if row is None else (row.signup_cancelled_at, row.sessions_valid_after)


@pytest.fixture
async def signups(databases: Databases) -> AsyncGenerator[SignUps]:
    async with ava_client(databases.app) as client:
        yield SignUps(client, databases)


async def test_cancelling_a_web_signup_frees_its_address_and_marks_it(signups: SignUps) -> None:
    user_id = await signups.pending()
    cancelled = await signups.cancel(user_id)
    assert cancelled.json() == {"status": "cancelled"}
    assert await signups.email_of(user_id) is None
    row = await signups.row(user_id)
    assert row is not None and row[0] is not None


async def test_cancelling_ends_its_web_sessions(signups: SignUps) -> None:
    user_id = await signups.pending()
    await signups.cancel(user_id)
    row = await signups.row(user_id)
    assert row is not None and row[1] is not None


async def test_a_link_claimed_before_cancelling_can_not_connect_after(signups: SignUps) -> None:
    """Without withdrawing it, the bot's Yes would link a Telegram and let the shell in."""
    user_id = await signups.pending()
    made = await signups.client.post(f"/v1/people/{user_id}/chat-connect", headers=headers())
    token = made.json()["token"]
    asking = {"token": token, "telegram_user_id": TELEGRAM_ID}
    await signups.client.post("/v1/chat-connect/claim", json=asking, headers=headers())
    await signups.cancel(user_id)
    confirming = {**asking, "approve": True, "display_name": "Rina"}
    confirmed = await signups.client.post(
        "/v1/chat-connect/confirm", json=confirming, headers=headers()
    )
    assert confirmed.status_code == 410


async def test_an_approved_account_is_not_cancelled(signups: SignUps) -> None:
    user_id = await ready_person(signups.databases.app, telegram_user_id=None)
    await add_email(signups.databases.app, user_id, NEWCOMER)
    refused = await signups.cancel(user_id)
    assert refused.status_code == 409
    assert await signups.email_of(user_id) == NEWCOMER


async def test_a_signup_whose_whatsapp_is_connected_is_not_cancelled(signups: SignUps) -> None:
    user_id = await signups.pending()
    await connect_directly(signups.databases.app, user_id, "6281200000001@c.us")
    refused = await signups.cancel(user_id)
    assert refused.status_code == 409
    assert await signups.email_of(user_id) == NEWCOMER


async def test_the_purge_deletes_a_cancelled_signup_at_once(signups: SignUps) -> None:
    user_id = await signups.pending()
    await signups.cancel(user_id)
    result = await purge_expired(signups.databases.owner, datetime.now(UTC))
    assert result.sign_ups.unconnected_accounts == 1
    assert await signups.row(user_id) is None


async def test_the_purge_keeps_a_chatless_account_never_cancelled(signups: SignUps) -> None:
    """An account from before Telegram sign-in has neither chat nor email (bug 66): old,
    and with no recent acceptance, it would go if the purge forgot to ask for an email."""
    user_id = await signups.pending(email=None, has_accepted=False)
    await purge_expired(signups.databases.owner, datetime.now(UTC) + timedelta(days=1))
    assert await signups.row(user_id) is not None
