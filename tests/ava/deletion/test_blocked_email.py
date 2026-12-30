"""A blocked person's email on the blocked list (bug 86, D94): once the purge deletes them,
the same email can't open a new account by web sign-up, and the refusal shows only at the
last step, so asking for and typing a code still answer as for anyone. The admin can remove
the entry by typing the email, and someone who deleted themselves is never listed. A
blocked person back with a new chat can't add the listed email to that account either."""

import base64
import time
import uuid
from collections.abc import AsyncGenerator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest
from sqlalchemy import func, select

from ava.agreement import CURRENT_VERSION
from ava.api.email import CODE_GONE
from ava.content.account_tables import account_emails
from ava.content.tables import users
from ava.deletion.blocked_list import blocked_list_key
from ava.deletion.owners import DeletionLists, purge_due_deletions, request_deletion
from ava.entries.file_store import FileStore
from ava.metadata.records import Owner
from ava.metadata.vocabulary import OwnerKind
from ava.people.approvals import block_person
from ava.signin.email_sender import FakeEmailSender

from ...conftest import Databases
from ...support.ava_client import MASTER_KEY, admin_headers, headers
from ...support.email_people import add_email_by_code, ask_add_code
from ...support.web_harness import ava_http
from ...support.whatsapp_people import add_email, ready_person

LISTED = "Dewi.Lestari@gmail.com"
ALIAS = "dewilestari+yosan@googlemail.com"  # the same Gmail inbox
FRESH = "someone.new@example.com"
AFTER_THE_GRACE = timedelta(days=8)


class Signups:
    def __init__(self, client: httpx.AsyncClient, sender: FakeEmailSender, databases: Databases):
        self.client = client
        self.sender = sender
        self.databases = databases

    async def ask_code(self, email: str) -> httpx.Response:
        return await self.client.post("/v1/email-codes", json={"email": email}, headers=headers())

    async def redeem(self, email: str) -> httpx.Response:
        body = {"email": email, "code": self.sender.last_code_to(email)}
        return await self.client.post("/v1/email-codes/redeem", json=body, headers=headers())

    async def accept(self, email: str) -> httpx.Response:
        body = {
            "email": email,
            "agreement_version": CURRENT_VERSION,
            "proven_at": int(time.time()),
        }
        return await self.client.post("/v1/email-signups", json=body, headers=headers())

    async def people(self) -> int:
        async with self.databases.owner.connect() as connection:
            return await connection.scalar(select(func.count()).select_from(users)) or 0

    async def purge(self, tmp_path: Path) -> int:
        later = datetime.now(UTC) + AFTER_THE_GRACE
        key = blocked_list_key(base64.b64decode(MASTER_KEY))
        run = await purge_due_deletions(
            self.databases.owner, later, FileStore(tmp_path), lists=DeletionLists(key)
        )
        return len(run.deleted)


@pytest.fixture
async def signups(databases: Databases, tmp_path: Path) -> AsyncGenerator[Signups]:
    sender = FakeEmailSender()
    async with ava_http(databases, tmp_path, email_sender=sender, is_web_signup_on=True) as ava:
        yield Signups(ava, sender, databases)


async def _person_with_email(signups: Signups) -> uuid.UUID:
    user_id = await ready_person(signups.databases.app, telegram_user_id=4242)
    await add_email(signups.databases.app, user_id, LISTED)
    return user_id


async def _blocked_and_purged(signups: Signups, tmp_path: Path) -> None:
    user_id = await _person_with_email(signups)
    async with signups.databases.app.begin() as connection:
        await block_person(connection, user_id, datetime.now(UTC))
    assert await signups.purge(tmp_path) == 1


async def test_a_blocked_persons_email_opens_no_new_account(
    signups: Signups, tmp_path: Path
) -> None:
    await _blocked_and_purged(signups, tmp_path)
    before = await signups.people()
    refused = await signups.accept(LISTED)
    assert refused.status_code == 410
    assert await signups.people() == before


async def test_a_gmail_alias_of_the_blocked_email_opens_nothing_either(
    signups: Signups, tmp_path: Path
) -> None:
    await _blocked_and_purged(signups, tmp_path)
    assert (await signups.accept(ALIAS)).status_code == 410


async def test_codes_for_a_listed_email_answer_as_for_anyone(
    signups: Signups, tmp_path: Path
) -> None:
    """The never-reveal rule: only the last step, for the inbox's holder, says no."""
    await _blocked_and_purged(signups, tmp_path)
    listed, fresh = await signups.ask_code(LISTED), await signups.ask_code(FRESH)
    assert (listed.status_code, listed.json()) == (fresh.status_code, fresh.json())
    assert [email.to for email in signups.sender.sent] == [LISTED, FRESH]
    proven_listed, proven_fresh = await signups.redeem(LISTED), await signups.redeem(FRESH)
    assert proven_listed.status_code == proven_fresh.status_code == 200
    assert proven_listed.json()["status"] == proven_fresh.json()["status"] == "unregistered"


async def test_after_the_admin_removes_the_email_it_can_sign_up(
    signups: Signups, tmp_path: Path
) -> None:
    await _blocked_and_purged(signups, tmp_path)
    removed = await signups.client.post(
        "/v1/admin/blocked-list/removals", json={"identifier": ALIAS}, headers=admin_headers()
    )
    assert removed.json() == {"removed": 1}
    assert (await signups.accept(LISTED)).status_code == 200


async def test_someone_who_deleted_themselves_can_sign_up_with_their_email(
    signups: Signups, tmp_path: Path
) -> None:
    owner = Owner(kind=OwnerKind.USER, owner_id=await _person_with_email(signups))
    async with signups.databases.app.begin() as connection:
        await request_deletion(connection, owner, datetime.now(UTC))
    assert await signups.purge(tmp_path) == 1
    assert (await signups.accept(LISTED)).status_code == 200


async def _back_with_a_new_chat(signups: Signups, tmp_path: Path) -> uuid.UUID:
    await _blocked_and_purged(signups, tmp_path)
    return await ready_person(signups.databases.app, telegram_user_id=5151)


async def _emails_of(signups: Signups, user_id: uuid.UUID) -> list[str]:
    async with signups.databases.owner.connect() as connection:
        rows = await connection.scalars(
            select(account_emails.c.email).where(account_emails.c.user_id == user_id)
        )
        return list(rows)


async def test_a_new_account_cannot_add_the_blocked_email(signups: Signups, tmp_path: Path) -> None:
    user_id = await _back_with_a_new_chat(signups, tmp_path)
    refused = await add_email_by_code(signups.client, signups.sender, user_id, ALIAS)
    assert (refused.status_code, refused.json()) == (410, {"detail": CODE_GONE})
    assert await _emails_of(signups, user_id) == []


async def test_asking_to_add_a_listed_email_answers_as_for_anyone(
    signups: Signups, tmp_path: Path
) -> None:
    user_id = await _back_with_a_new_chat(signups, tmp_path)
    listed = await ask_add_code(signups.client, user_id, LISTED)
    fresh = await ask_add_code(signups.client, user_id, FRESH)
    assert (listed.status_code, listed.json()) == (fresh.status_code, fresh.json())
    assert [email.to for email in signups.sender.sent] == [LISTED, FRESH]


async def test_a_new_account_can_add_an_unlisted_email(signups: Signups, tmp_path: Path) -> None:
    user_id = await _back_with_a_new_chat(signups, tmp_path)
    added = await add_email_by_code(signups.client, signups.sender, user_id, FRESH)
    assert added.json() == {"status": "verified"}
    assert await _emails_of(signups, user_id) == [FRESH]
