"""After a web sign-up (D94): Connect Telegram lets the pending account in, a Telegram on
the blocked list (D91) can't connect, and an account that never connects a chat is deleted
by the daily purge after 7 days."""

import time
import uuid
from collections.abc import AsyncGenerator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest
from sqlalchemy import select

from ava.agreement import CURRENT_VERSION
from ava.content.tables import users
from ava.deletion.retention import purge_expired
from ava.deletion.unconnected import UNCONNECTED_LIFETIME
from ava.signin.email_sender import FakeEmailSender
from tests.conftest import Databases
from tests.support.ava_client import headers
from tests.support.blocked_people import list_telegram_as_blocked
from tests.support.web_harness import ava_http

EMAIL = "dewi@example.com"
TELEGRAM_ID = 5151
A_DAY_AFTER_THE_LIFETIME = UNCONNECTED_LIFETIME + timedelta(days=1)


@pytest.fixture
async def ava(databases: Databases, tmp_path: Path) -> AsyncGenerator[httpx.AsyncClient]:
    sender = FakeEmailSender()
    async with ava_http(databases, tmp_path, email_sender=sender, is_web_signup_on=True) as client:
        yield client


async def _signed_up(ava: httpx.AsyncClient) -> uuid.UUID:
    body = {"email": EMAIL, "agreement_version": CURRENT_VERSION, "proven_at": int(time.time())}
    answer = await ava.post("/v1/email-signups", json=body, headers=headers())
    return uuid.UUID(answer.json()["user_id"])


async def _claim_and_confirm(
    ava: httpx.AsyncClient, user_id: uuid.UUID
) -> tuple[httpx.Response, httpx.Response]:
    """What bot/connect_chat.py sends when the person opens the link and taps Connect."""
    link = await ava.post(f"/v1/people/{user_id}/chat-connect", headers=headers())
    who = {"token": link.json()["token"], "telegram_user_id": TELEGRAM_ID}
    claimed = await ava.post("/v1/chat-connect/claim", json=who, headers=headers())
    confirm = {**who, "approve": True, "display_name": "Dewi"}
    confirmed = await ava.post("/v1/chat-connect/confirm", json=confirm, headers=headers())
    return claimed, confirmed


async def _account(databases: Databases, user_id: uuid.UUID) -> tuple[int | None, str] | None:
    """The account's Telegram id and status; None once it is deleted."""
    query = select(users.c.telegram_user_id, users.c.approval_status).where(
        users.c.user_id == user_id
    )
    async with databases.owner.connect() as connection:
        row = (await connection.execute(query)).one_or_none()
    return None if row is None else (row.telegram_user_id, str(row.approval_status))


async def test_connecting_telegram_lets_a_web_sign_up_in(
    ava: httpx.AsyncClient, databases: Databases
) -> None:
    user_id = await _signed_up(ava)
    claimed, confirmed = await _claim_and_confirm(ava, user_id)
    assert (claimed.status_code, confirmed.status_code) == (200, 200)
    assert await _account(databases, user_id) == (TELEGRAM_ID, "approved")


async def test_a_blocked_telegram_cannot_connect_a_web_sign_up(
    ava: httpx.AsyncClient, databases: Databases
) -> None:
    await list_telegram_as_blocked(databases, TELEGRAM_ID)
    user_id = await _signed_up(ava)
    claimed, confirmed = await _claim_and_confirm(ava, user_id)
    assert (claimed.status_code, confirmed.status_code) == (403, 403)
    assert await _account(databases, user_id) == (None, "pending")


async def test_a_web_sign_up_that_never_connects_is_deleted_after_7_days(
    ava: httpx.AsyncClient, databases: Databases
) -> None:
    user_id = await _signed_up(ava)
    result = await purge_expired(databases.owner, datetime.now(UTC) + A_DAY_AFTER_THE_LIFETIME)
    assert result.sign_ups.unconnected_accounts == 1
    assert await _account(databases, user_id) is None


async def test_a_web_sign_up_within_its_7_days_is_kept(
    ava: httpx.AsyncClient, databases: Databases
) -> None:
    user_id = await _signed_up(ava)
    await purge_expired(databases.owner, datetime.now(UTC) + timedelta(days=6))
    assert await _account(databases, user_id) == (None, "pending")


async def test_a_connected_web_sign_up_is_kept_after_7_days(
    ava: httpx.AsyncClient, databases: Databases
) -> None:
    user_id = await _signed_up(ava)
    await _claim_and_confirm(ava, user_id)
    await purge_expired(databases.owner, datetime.now(UTC) + A_DAY_AFTER_THE_LIFETIME)
    assert await _account(databases, user_id) == (TELEGRAM_ID, "approved")
