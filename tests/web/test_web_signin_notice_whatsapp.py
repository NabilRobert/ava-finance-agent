"""A WhatsApp-only person signing in on the web (D117): Ava keeps their notice with the
sign-in itself, so the web asks Ava nothing more, and a slow or failing Ava can't hold it up."""

import uuid
from collections.abc import AsyncGenerator
from pathlib import Path

import httpx
import pytest
from sqlalchemy import select

from ava.content.tables import users
from ava.signin.email_sender import FakeEmailSender

from ..conftest import Databases
from ..support.web_harness import Web, ava_http, web_for
from ..support.whatsapp_people import add_email, connected_person

RINA = "rina@example.com"
FROM_AVA = {"X-Requested-With": "ava"}
REACH = "/reach"  # where the web asks for someone's Telegram, to send the bot's notice


@pytest.fixture
async def sender() -> FakeEmailSender:
    return FakeEmailSender()


@pytest.fixture
async def ava(
    databases: Databases, tmp_path: Path, sender: FakeEmailSender
) -> AsyncGenerator[httpx.AsyncClient]:
    async with ava_http(databases, tmp_path, email_sender=sender) as http:
        yield http


@pytest.fixture
async def web(ava: httpx.AsyncClient) -> AsyncGenerator[Web]:
    async with web_for(ava, is_email_signin_on=True) as harness:
        yield harness


async def _sign_in(web: Web, sender: FakeEmailSender) -> httpx.Response:
    asked = {"email": RINA, "turnstile_token": "token-from-the-widget"}
    await web.browser.post("/api/login/email/code", json=asked, headers=FROM_AVA)
    body = {"email": RINA, "code": sender.last_code_to(RINA)}
    return await web.browser.post("/api/login/email", json=body, headers=FROM_AVA)


async def _is_owed(databases: Databases, user_id: uuid.UUID) -> bool:
    query = select(users.c.signin_notice_due_at).where(users.c.user_id == user_id)
    async with databases.owner.connect() as connection:
        return await connection.scalar(query) is not None


async def test_the_sign_in_works_and_is_owed_while_ava_fails_every_later_call(
    databases: Databases, web: Web, ava: httpx.AsyncClient, sender: FakeEmailSender
) -> None:
    person, _ = await connected_person(databases.app, telegram_user_id=None)
    await add_email(databases.app, person, RINA)
    asked: list[str] = []

    async def fail_after_the_sign_in(request: httpx.Request) -> None:
        asked.append(request.url.path)
        if request.url.path.endswith(REACH):
            raise httpx.ReadTimeout("Ava took too long", request=request)

    ava.event_hooks["request"].append(fail_after_the_sign_in)
    signed_in = await _sign_in(web, sender)
    assert signed_in.status_code == 200
    assert asked[-1] == "/v1/email-codes/redeem"  # nothing asked after it, so nothing to wait for
    assert await _is_owed(databases, person)
    assert web.told_with_buttons == []
