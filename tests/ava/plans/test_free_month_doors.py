"""Every way in checks the free-month list (D160, src/ava/plans/free_month_list.py): a web
sign-up, Connect Telegram, adding an email, and WhatsApp's sign-up and connect. Whoever comes
in with a listed identifier has their free month end the day before. Someone the admin gave the
month to keeps it through every door after (bug 290), until their account is deleted."""

import base64
import time
import uuid
from collections.abc import AsyncGenerator
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
from sqlalchemy import insert, select

from ava.agreement import CURRENT_VERSION
from ava.content.blocked_tables import free_month_fingerprints
from ava.content.tables import users
from ava.deletion.blocked_list import Identifier, IdentifierKind, fingerprint
from ava.deletion.owners import DeletionLists, delete_owner_now
from ava.entries.file_store import FileStore
from ava.metadata.records import Owner
from ava.metadata.vocabulary import OwnerKind
from ava.plans.free_month_list import FreeMonthList, free_month_list_key
from ava.signin.email_sender import FakeEmailSender

from ...conftest import Databases
from ...support.ava_client import MASTER_KEY, admin_headers, headers
from ...support.email_people import add_email_by_code
from ...support.payments import STARTS_ON
from ...support.web_harness import ava_http
from ...support.whatsapp_fixtures import new_lid
from ...support.whatsapp_people import ready_person
from ...support.whatsapp_talk import talk

EMAIL = "dewi@example.com"
PHONE = "628123450000"
TELEGRAM_ID = 5151
KEY = free_month_list_key(base64.b64decode(MASTER_KEY))


class Web:
    def __init__(self, client: httpx.AsyncClient, sender: FakeEmailSender) -> None:
        self.client = client
        self.sender = sender


@pytest.fixture
async def web(databases: Databases, tmp_path: Path) -> AsyncGenerator[Web]:
    sender = FakeEmailSender()
    async with ava_http(databases, tmp_path, email_sender=sender, is_web_signup_on=True) as client:
        yield Web(client, sender)


async def _listed(databases: Databases, kind: IdentifierKind, value: str) -> None:
    """As the purge leaves it when it deletes someone whose free month had begun."""
    async with databases.owner.begin() as connection:
        await connection.execute(
            insert(free_month_fingerprints).values(
                fingerprint=fingerprint(KEY, Identifier(kind, value)),
                identifier_kind=kind.value,
                listed_on=datetime.now(UTC).date(),
            )
        )


async def _is_free_month_used(databases: Databases, user_id: uuid.UUID | str) -> bool:
    async with databases.owner.connect() as connection:
        ends_on = await connection.scalar(
            select(users.c.free_month_ends_on).where(users.c.user_id == uuid.UUID(str(user_id)))
        )
    return ends_on is not None


async def _signed_up_by_email(web: Web) -> uuid.UUID:
    body = {"email": EMAIL, "agreement_version": CURRENT_VERSION, "proven_at": int(time.time())}
    answer = await web.client.post("/v1/email-signups", json=body, headers=headers())
    return uuid.UUID(answer.json()["user_id"])


async def _connect_telegram(web: Web, user_id: uuid.UUID) -> None:
    link = await web.client.post(f"/v1/people/{user_id}/chat-connect", headers=headers())
    who = {"token": link.json()["token"], "telegram_user_id": TELEGRAM_ID}
    await web.client.post("/v1/chat-connect/claim", json=who, headers=headers())
    confirm = {**who, "approve": True, "display_name": "Dewi"}
    answer = await web.client.post("/v1/chat-connect/confirm", json=confirm, headers=headers())
    assert answer.status_code == 200


async def _given_by_the_admin(web: Web) -> str:
    """The admin types the person's email; what Ava says of their account."""
    path, body = "/v1/admin/free-month-list/removals", {"identifier": EMAIL}
    answer = await web.client.post(path, json=body, headers=admin_headers())
    return answer.json()["account"]


async def test_a_web_sign_up_with_a_listed_email_has_used_its_free_month(
    web: Web, databases: Databases
) -> None:
    await _listed(databases, IdentifierKind.EMAIL, EMAIL)
    assert await _is_free_month_used(databases, await _signed_up_by_email(web))


async def test_a_web_sign_up_with_a_new_email_keeps_its_free_month(
    web: Web, databases: Databases
) -> None:
    assert not await _is_free_month_used(databases, await _signed_up_by_email(web))


async def test_connecting_a_listed_telegram_uses_the_free_month(
    web: Web, databases: Databases
) -> None:
    await _listed(databases, IdentifierKind.TELEGRAM, str(TELEGRAM_ID))
    user_id = await _signed_up_by_email(web)
    await _connect_telegram(web, user_id)
    assert await _is_free_month_used(databases, user_id)


async def test_adding_a_listed_email_uses_the_free_month(web: Web, databases: Databases) -> None:
    await _listed(databases, IdentifierKind.EMAIL, EMAIL)
    user_id = await ready_person(databases.app)
    added = await add_email_by_code(web.client, web.sender, user_id, EMAIL)
    assert added.status_code == 200
    assert await _is_free_month_used(databases, user_id)


async def test_signing_up_on_whatsapp_with_a_listed_phone_uses_the_free_month(
    databases: Databases,
) -> None:
    await _listed(databases, IdentifierKind.PHONE, PHONE)
    lid = new_lid()
    async with talk(databases.app) as chat:
        chat.waha.pair(lid, PHONE)
        await chat.say(lid, "halo")
        await chat.say(lid, "setuju")
        user_id = chat.newcomers.told[0]
    assert await _is_free_month_used(databases, user_id)


async def test_connecting_a_listed_whatsapp_uses_the_free_month(databases: Databases) -> None:
    lid = new_lid()
    await _listed(databases, IdentifierKind.WHATSAPP, lid)
    async with talk(databases.app) as chat:
        user_id = await ready_person(databases.app)
        await chat.say(lid, f"HUBUNGKAN {await chat.new_code(user_id)}")
        confirmed = await chat.ava.post(
            "/v1/whatsapp/confirmations", json={"whatsapp_id": lid}, headers=headers()
        )
    assert confirmed.status_code == 200
    assert await _is_free_month_used(databases, user_id)


async def test_a_month_given_back_survives_connecting_the_old_telegram(
    web: Web, databases: Databases
) -> None:
    """Their deleted account had an email and a Telegram; only the email is back so far."""
    await _listed(databases, IdentifierKind.EMAIL, EMAIL)
    await _listed(databases, IdentifierKind.TELEGRAM, str(TELEGRAM_ID))
    user_id = await _signed_up_by_email(web)
    assert await _given_by_the_admin(web) == "changed"
    await _connect_telegram(web, user_id)
    assert not await _is_free_month_used(databases, user_id)


async def test_a_month_given_before_it_was_ever_cut_is_not_cut_by_the_old_telegram(
    web: Web, databases: Databases
) -> None:
    await _listed(databases, IdentifierKind.TELEGRAM, str(TELEGRAM_ID))
    user_id = await _signed_up_by_email(web)
    assert await _given_by_the_admin(web) == "unchanged"
    await _connect_telegram(web, user_id)
    assert not await _is_free_month_used(databases, user_id)


async def test_a_new_account_after_a_deletion_is_cut_though_the_old_one_was_given_the_month(
    web: Web, databases: Databases, tmp_path: Path
) -> None:
    await _listed(databases, IdentifierKind.EMAIL, EMAIL)
    gone = Owner(kind=OwnerKind.USER, owner_id=await _signed_up_by_email(web))
    assert await _given_by_the_admin(web) == "changed"
    lists = DeletionLists(free_month=FreeMonthList(KEY, STARTS_ON))
    files = FileStore(tmp_path / "files")
    await delete_owner_now(databases.owner, gone, datetime.now(UTC), files, lists)
    assert await _is_free_month_used(databases, await _signed_up_by_email(web))
