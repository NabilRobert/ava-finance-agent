"""WhatsApp as a web sign-up's first chat (D87): a pending email account gets a code, and
its "YA" lets it in, as Telegram's connect does (D78). The admin hears of the newcomer."""

import uuid
from collections.abc import AsyncGenerator
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import select

from ava.content.tables import users
from ava.metadata.vocabulary import ApprovalStatus
from ava.retention import purge_expired
from ava.unconnected import UNCONNECTED_LIFETIME
from tests.ava_client import ava_client, headers
from tests.conftest import Databases
from tests.whatsapp_people import add_email, ready_person, set_status, whatsapp_id_of

NUMBER = "628000000001"
LID = "111222333@lid"
EMAIL = "rina.putri@gmail.com"


@pytest.fixture
async def ava(
    databases: Databases, monkeypatch: pytest.MonkeyPatch
) -> AsyncGenerator[httpx.AsyncClient]:
    monkeypatch.setenv("AVA_WHATSAPP_NUMBER", NUMBER)
    async with ava_client(databases.app) as client:
        yield client


async def _web_sign_up(databases: Databases, has_accepted: bool = True) -> uuid.UUID:
    """An account opened on the web by email: pending, no Telegram, no name (D78)."""
    user_id = await ready_person(
        databases.app, telegram_user_id=None, username=None, has_accepted=has_accepted
    )
    await set_status(databases.app, user_id, ApprovalStatus.PENDING)
    await add_email(databases.app, user_id, EMAIL)
    return user_id


async def _connect(ava: httpx.AsyncClient, user_id: uuid.UUID) -> httpx.Response:
    made = await ava.post(f"/v1/people/{user_id}/whatsapp/codes", headers=headers())
    claim = {"code": made.json()["code"], "whatsapp_id": LID, "phone": "628111"}
    await ava.post("/v1/whatsapp/claims", json=claim, headers=headers())
    return await ava.post(
        "/v1/whatsapp/confirmations", json={"whatsapp_id": LID}, headers=headers()
    )


async def _status(databases: Databases, user_id: uuid.UUID) -> str:
    async with databases.app.connect() as connection:
        found = await connection.scalar(
            select(users.c.approval_status).where(users.c.user_id == user_id)
        )
    return str(found)


async def test_a_web_sign_up_is_let_in_by_its_whatsapp_ya(
    databases: Databases, ava: httpx.AsyncClient
) -> None:
    user_id = await _web_sign_up(databases)
    confirmed = await _connect(ava, user_id)
    assert confirmed.status_code == 200
    assert await _status(databases, user_id) == ApprovalStatus.APPROVED
    assert await whatsapp_id_of(databases.app, user_id) == LID


async def test_the_newcomer_is_named_for_the_admin_by_its_masked_email(
    databases: Databases, ava: httpx.AsyncClient
) -> None:
    confirmed = await _connect(ava, await _web_sign_up(databases))
    assert confirmed.json()["is_newcomer"] is True
    assert confirmed.json()["account"] == "r***@gmail.com"


async def test_reconnecting_an_approved_account_is_not_a_newcomer(
    databases: Databases, ava: httpx.AsyncClient
) -> None:
    confirmed = await _connect(ava, await ready_person(databases.app))
    assert confirmed.json()["is_newcomer"] is False


async def test_a_sign_up_that_has_not_accepted_the_agreement_gets_no_code(
    databases: Databases, ava: httpx.AsyncClient
) -> None:
    user_id = await _web_sign_up(databases, has_accepted=False)
    response = await ava.post(f"/v1/people/{user_id}/whatsapp/codes", headers=headers())
    assert response.json()["status"] == "refused"


async def test_a_sign_up_on_whatsapp_survives_the_7_day_clean_up(
    databases: Databases, ava: httpx.AsyncClient
) -> None:
    user_id = await _web_sign_up(databases)
    await _connect(ava, user_id)
    a_week_later = datetime.now(UTC) + UNCONNECTED_LIFETIME + timedelta(days=1)
    await purge_expired(databases.owner, a_week_later)
    assert await whatsapp_id_of(databases.app, user_id) == LID
