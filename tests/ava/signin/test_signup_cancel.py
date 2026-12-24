"""Cancel sign-up (bug 111): a web sign-up with no chat yet can be cancelled from its page.
Its address is free at once, its connect links and sessions end, and the next daily purge
deletes it; any other account answers 409 and keeps everything. A cancel racing the bot's
Yes never strips the account the Yes connected (bug 114)."""

import asyncio
import uuid
from collections.abc import AsyncGenerator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import select, update

from ava.content.account_tables import account_emails
from ava.content.tables import users
from ava.deletion.retention import purge_expired
from ava.metadata.vocabulary import ApprovalStatus

# _take_claimed is the Yes's first step, run alone to stop the Yes between its two locks.
from ava.signin.chat_connect import Connected, TelegramAccount, _take_claimed, confirm_connect  # pyright: ignore[reportPrivateUsage]
from ava.signin.signup_cancel import cancel_signup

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
RINA = TelegramAccount(TELEGRAM_ID, "Rina", None)
# Long enough for a cancel that isn't held by the lock to finish against a local database.
SECONDS_TO_SHOW_IT_WAITS = 0.5
SECONDS_BEFORE_GIVING_UP = 5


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

    async def claimed_token(self, user_id: uuid.UUID) -> str:
        """A connect token the bot has claimed for TELEGRAM_ID, waiting for its Yes."""
        made = await self.client.post(f"/v1/people/{user_id}/chat-connect", headers=headers())
        token: str = made.json()["token"]
        asking = {"token": token, "telegram_user_id": TELEGRAM_ID}
        await self.client.post("/v1/chat-connect/claim", json=asking, headers=headers())
        return token

    async def say_yes(self, token: str) -> httpx.Response:
        confirming = {
            "token": token,
            "telegram_user_id": TELEGRAM_ID,
            "approve": True,
            "display_name": "Rina",
        }
        return await self.client.post(
            "/v1/chat-connect/confirm", json=confirming, headers=headers()
        )

    async def chat_of(self, user_id: uuid.UUID) -> tuple[str, int | None]:
        """(approval_status, telegram_user_id): None means no Telegram is linked."""
        async with self.databases.owner.connect() as connection:
            found = await connection.execute(
                select(users.c.approval_status, users.c.telegram_user_id).where(
                    users.c.user_id == user_id
                )
            )
            row = found.one()
        return str(row.approval_status), row.telegram_user_id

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
    token = await signups.claimed_token(user_id)
    await signups.cancel(user_id)
    confirmed = await signups.say_yes(token)
    assert confirmed.status_code == 410


async def test_a_cancel_racing_the_bots_yes_waits_for_it_and_refuses(signups: SignUps) -> None:
    """The Yes has linked the Telegram but not committed when the cancel reads the row."""
    user_id = await signups.pending()
    token = await signups.claimed_token(user_id)
    now = datetime.now(UTC)
    engine = signups.databases.app
    async with engine.connect() as confirming, engine.connect() as cancelling:
        await confirming.begin()
        assert isinstance(await confirm_connect(confirming, token, RINA, now), Connected)
        await cancelling.begin()
        cancel = asyncio.create_task(cancel_signup(cancelling, user_id, now))
        try:
            finished, _ = await asyncio.wait({cancel}, timeout=SECONDS_TO_SHOW_IT_WAITS)
            assert not finished, "the cancel should wait for the Yes's locks"
            await confirming.commit()
            is_cancelled = await asyncio.wait_for(cancel, timeout=SECONDS_BEFORE_GIVING_UP)
            await cancelling.commit()
        finally:
            cancel.cancel()
    assert is_cancelled is False
    assert await signups.email_of(user_id) == NEWCOMER
    row = await signups.row(user_id)
    assert row is not None and row[0] is None
    assert await signups.chat_of(user_id) == (ApprovalStatus.APPROVED, TELEGRAM_ID)


async def test_a_cancel_waits_behind_a_yes_holding_only_its_code(signups: SignUps) -> None:
    """The Yes has taken its code but not yet the account: a cancel that locked the account
    first would deadlock with it, and Postgres would fail one side."""
    user_id = await signups.pending()
    token = await signups.claimed_token(user_id)
    now = datetime.now(UTC)
    engine = signups.databases.app
    async with engine.connect() as confirming, engine.connect() as cancelling:
        await confirming.begin()
        assert await _take_claimed(confirming, token, RINA.telegram_user_id, now) == user_id
        await cancelling.begin()
        cancel = asyncio.create_task(cancel_signup(cancelling, user_id, now))
        try:
            finished, _ = await asyncio.wait({cancel}, timeout=SECONDS_TO_SHOW_IT_WAITS)
            assert not finished, "the cancel should wait for the Yes's code"
            # The rest of the Yes: it needs the account's row, which the cancel must not hold.
            await asyncio.wait_for(
                confirming.execute(
                    update(users)
                    .where(users.c.user_id == user_id)
                    .values(telegram_user_id=TELEGRAM_ID, approval_status=ApprovalStatus.APPROVED)
                ),
                timeout=SECONDS_BEFORE_GIVING_UP,
            )
            await confirming.commit()
            is_cancelled = await asyncio.wait_for(cancel, timeout=SECONDS_BEFORE_GIVING_UP)
            await cancelling.commit()
        finally:
            cancel.cancel()
    assert is_cancelled is False
    assert await signups.chat_of(user_id) == (ApprovalStatus.APPROVED, TELEGRAM_ID)


async def test_the_bots_yes_never_lets_in_a_cancelled_signup(signups: SignUps) -> None:
    """A row marked cancelled, its token somehow still live, stays a shell for the purge."""
    user_id = await signups.pending()
    token = await signups.claimed_token(user_id)
    async with signups.databases.owner.begin() as connection:
        await connection.execute(
            update(users)
            .where(users.c.user_id == user_id)
            .values(signup_cancelled_at=datetime.now(UTC))
        )
    confirmed = await signups.say_yes(token)
    assert confirmed.status_code == 410
    assert await signups.chat_of(user_id) == (ApprovalStatus.PENDING, None)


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
