"""The blocked list (D91): when the purge deletes a blocked person it keeps fingerprints of
their chat identifiers, so the same Telegram account can't sign up again; the admin can
remove an entry by typing the id; and a person who deleted themselves can come back."""

import base64
import uuid
from collections.abc import AsyncGenerator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import func, insert, select

from ava.agreement import CURRENT_VERSION
from ava.content.blocked_tables import blocked_fingerprints
from ava.content.tables import users
from ava.content.whatsapp_tables import whatsapp_accounts
from ava.deletion.blocked_list import (
    Identifier,
    IdentifierKind,
    blocked_list_key,
    is_blocked,
    is_blocked_whatsapp,
    remove_blocked,
)
from ava.deletion.owner_jobs import run_deletions
from ava.deletion.owners import GRACE_PERIOD, DeletionLists, purge_due_deletions, request_deletion
from ava.entries.file_store import FileStore
from ava.metadata.records import Owner
from ava.metadata.vocabulary import OwnerKind
from ava.people.approvals import block_person
from ava.settings import AvaSettings
from bot.button_data import AcceptTerms

from ...conftest import Databases
from ...support.ava_client import MASTER_KEY, add_person, admin_headers, ava_client
from ...support.bot_conversation import PERSON_ID, Conversation, talk_to_bot

KEY = blocked_list_key(base64.b64decode(MASTER_KEY))
LID = "123456789012345@lid"
PHONE = "6281234567890"
AFTER_THE_BLOCK = timedelta(days=8)


@pytest.fixture
async def talk(databases: Databases, tmp_path: Path) -> AsyncGenerator[Conversation]:
    async with talk_to_bot(databases, tmp_path) as conversation:
        await conversation.agree_and_set_up()
        yield conversation


async def _purge(databases: Databases, tmp_path: Path, key: bytes | None = KEY) -> int:
    later = datetime.now(UTC) + AFTER_THE_BLOCK
    run = await purge_due_deletions(
        databases.owner, later, FileStore(tmp_path), lists=DeletionLists(key)
    )
    return len(run.deleted)


async def _block_and_purge(talk: Conversation, tmp_path: Path) -> None:
    async with talk.databases.app.begin() as connection:
        await block_person(connection, await talk.user_id(), datetime.now(UTC))
    assert await _purge(talk.databases, tmp_path) == 1


async def _has_account(talk: Conversation) -> bool:
    async with talk.databases.owner.connect() as connection:
        found = await connection.scalar(
            select(func.count()).where(users.c.telegram_user_id == PERSON_ID)
        )
    return bool(found)


async def test_a_purged_blocked_person_is_silently_refused_on_telegram(
    talk: Conversation, tmp_path: Path
) -> None:
    await _block_and_purge(talk, tmp_path)
    before = len(talk.seen())
    await talk.person.say("/start")
    await talk.person.say("kopi 20rb")
    assert talk.seen()[before:] == []
    assert not await _has_account(talk)


async def test_an_old_agreement_button_registers_nobody_on_the_blocked_list(
    talk: Conversation, tmp_path: Path
) -> None:
    await _block_and_purge(talk, tmp_path)
    seen, admin_saw = len(talk.seen()), len(talk.admin_saw())
    await talk.person.tap(AcceptTerms(answer="yes", version=CURRENT_VERSION).pack())
    assert not await _has_account(talk)
    assert (talk.seen()[seen:], talk.admin_saw()[admin_saw:]) == ([], [])


async def test_an_invite_link_says_nothing_to_someone_on_the_blocked_list(
    talk: Conversation, tmp_path: Path
) -> None:
    await _block_and_purge(talk, tmp_path)
    before = len(talk.seen())
    await talk.person.say("/start join_SomeInviteToken")
    assert talk.seen()[before:] == []


async def test_the_list_keeps_only_fingerprints(talk: Conversation, tmp_path: Path) -> None:
    await _block_and_purge(talk, tmp_path)
    async with talk.databases.owner.connect() as connection:
        rows = (await connection.execute(select(blocked_fingerprints))).all()
    assert [row.identifier_kind for row in rows] == ["telegram"]
    assert str(PERSON_ID) not in rows[0].fingerprint
    assert set(blocked_fingerprints.c.keys()) == {"fingerprint", "identifier_kind", "listed_on"}


async def test_after_the_admin_removes_the_entry_they_can_sign_up_again(
    talk: Conversation, tmp_path: Path
) -> None:
    await _block_and_purge(talk, tmp_path)
    async with ava_client(talk.databases.app) as client:
        removed = await client.post(
            "/v1/admin/blocked-list/removals",
            json={"identifier": str(PERSON_ID)},
            headers=admin_headers(),
        )
        counted = await client.get("/v1/admin/blocked-list", headers=admin_headers())
    assert (removed.json(), counted.json()) == ({"removed": 1}, {"count": 0})
    await talk.agree_and_set_up()
    assert await _has_account(talk)


async def test_a_person_who_deleted_themselves_can_come_back(
    talk: Conversation, tmp_path: Path
) -> None:
    owner = Owner(kind=OwnerKind.USER, owner_id=await talk.user_id())
    async with talk.databases.app.begin() as connection:
        await request_deletion(connection, owner, datetime.now(UTC))
    assert await _purge(talk.databases, tmp_path) == 1
    await talk.agree_and_set_up()
    assert await _has_account(talk)
    assert await talk.count(blocked_fingerprints) == 0


async def _blocked_a_week_ago(talk: Conversation) -> None:
    long_ago = datetime.now(UTC) - AFTER_THE_BLOCK
    async with talk.databases.app.begin() as connection:
        await block_person(connection, await talk.user_id(), long_ago)


async def test_a_purge_without_the_key_keeps_a_blocked_person_rather_than_forget_them(
    talk: Conversation, tmp_path: Path
) -> None:
    await _blocked_a_week_ago(talk)
    run = await purge_due_deletions(talk.databases.owner, datetime.now(UTC), FileStore(tmp_path))
    assert (run.deleted, run.waiting_for_key) == ([], 1)
    assert await _has_account(talk)


async def test_a_blocked_person_waiting_for_the_key_does_not_hold_up_the_others(
    talk: Conversation, tmp_path: Path
) -> None:
    await _blocked_a_week_ago(talk)  # due first
    other = Owner(kind=OwnerKind.USER, owner_id=await add_person(talk.databases.app))
    async with talk.databases.app.begin() as connection:
        await request_deletion(connection, other, datetime.now(UTC) - 2 * GRACE_PERIOD)
    run = await purge_due_deletions(talk.databases.owner, datetime.now(UTC), FileStore(tmp_path))
    assert run.deleted == [other]


async def _blocked_whatsapp_person(
    databases: Databases, tmp_path: Path, whatsapp_id: str = LID, phone: str | None = PHONE
) -> None:
    user_id = await add_person(databases.app)
    async with databases.owner.begin() as connection:
        await connection.execute(
            insert(whatsapp_accounts).values(
                user_id=user_id,
                whatsapp_id=whatsapp_id,
                phone=phone,
                connected_at=datetime.now(UTC),
            )
        )
    async with databases.app.begin() as connection:
        await block_person(connection, user_id, datetime.now(UTC))
    assert await _purge(databases, tmp_path) == 1


async def test_a_purged_blocked_whatsapp_person_is_listed_by_id_and_phone(
    databases: Databases, tmp_path: Path
) -> None:
    await _blocked_whatsapp_person(databases, tmp_path)
    async with databases.app.connect() as connection:
        by_id = await is_blocked(connection, KEY, [Identifier(IdentifierKind.WHATSAPP, LID)])
        by_phone = await is_blocked(connection, KEY, [Identifier(IdentifierKind.PHONE, PHONE)])
        stranger = await is_blocked(
            connection, KEY, [Identifier(IdentifierKind.PHONE, "6289999999999")]
        )
    assert (by_id, by_phone, stranger) == (True, True, False)


async def test_whatsapps_check_matches_the_number_on_a_new_whatsapp_id(
    databases: Databases, tmp_path: Path
) -> None:
    await _blocked_whatsapp_person(databases, tmp_path)
    master_key = base64.b64decode(MASTER_KEY)
    async with databases.app.connect() as connection:
        same_number = await is_blocked_whatsapp(connection, master_key, "999@lid", PHONE)
        stranger = await is_blocked_whatsapp(connection, master_key, "998@lid", None)
    assert (same_number, stranger) == (True, False)


async def test_the_admin_removes_a_phone_typed_with_a_plus_and_spaces(
    databases: Databases, tmp_path: Path
) -> None:
    await _blocked_whatsapp_person(databases, tmp_path)
    async with databases.app.begin() as connection:
        removed = await remove_blocked(connection, KEY, "+62 812-3456-7890")
        still_by_id = await is_blocked(connection, KEY, [Identifier(IdentifierKind.WHATSAPP, LID)])
    assert (removed, still_by_id) == (1, True)


async def test_a_typed_phone_also_removes_a_whatsapp_id_that_is_still_the_number(
    databases: Databases, tmp_path: Path
) -> None:
    await _blocked_whatsapp_person(databases, tmp_path, whatsapp_id=f"{PHONE}@c.us", phone=None)
    async with databases.app.begin() as connection:
        removed = await remove_blocked(connection, KEY, "+62 812-3456-7890")
    assert removed == 1


class _Alerts:
    def __init__(self) -> None:
        self.sent: list[str] = []

    def send(self, text: str) -> None:
        self.sent.append(text)


def _job_settings(databases: Databases, tmp_path: Path, master_key: str | None) -> AvaSettings:
    return AvaSettings(
        owner_database_url=databases.owner.url.render_as_string(hide_password=False),
        files_dir=tmp_path,
        deletion_list=tmp_path / "deleted-owners.txt",
        master_key=master_key,
    )


async def test_the_daily_job_lists_a_blocked_person_with_the_master_key(
    talk: Conversation, tmp_path: Path
) -> None:
    await _blocked_a_week_ago(talk)
    run = await run_deletions(_job_settings(talk.databases, tmp_path, MASTER_KEY), _Alerts())
    assert (len(run.deleted), await talk.count(blocked_fingerprints)) == (1, 1)


async def test_the_daily_job_without_the_master_key_keeps_a_blocked_person_and_says_why(
    talk: Conversation, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("AVA_MASTER_KEY", raising=False)
    await _blocked_a_week_ago(talk)
    alerts = _Alerts()
    await run_deletions(_job_settings(talk.databases, tmp_path, None), alerts)
    assert await _has_account(talk)
    assert len(alerts.sent) == 1 and "AVA_MASTER_KEY" in alerts.sent[0]


@pytest.mark.parametrize(("method", "path"), [("GET", ""), ("POST", "/removals")])
async def test_the_blocked_list_routes_need_the_admin_key(
    databases: Databases, method: str, path: str
) -> None:
    async with ava_client(databases.app) as client:
        answer = await client.request(
            method,
            f"/v1/admin/blocked-list{path}",
            json={"identifier": str(uuid.uuid4().int)},
            headers={"X-Caller-Key": admin_headers()["X-Caller-Key"]},
        )
    assert answer.status_code == 401


async def test_a_purged_blocked_person_cannot_connect_telegram_to_a_web_sign_up(
    talk: Conversation, tmp_path: Path
) -> None:
    """D94: an account opened by email can't bring a blocked Telegram back. The bot says
    nothing, as to anyone blocked, and the account stays pending for the 7-day clean-up."""
    await _block_and_purge(talk, tmp_path)
    user_id, now = uuid.uuid4(), datetime.now(UTC)
    async with talk.databases.app.begin() as connection:
        await connection.execute(
            insert(users).values(user_id=user_id, created_at=now, approval_status="pending")
        )
    link = await talk.client.call("POST", f"/v1/people/{user_id}/chat-connect")
    before = len(talk.seen())
    await talk.person.say(f"/start connect_{link.json()['token']}")
    assert talk.seen()[before:] == []
    assert not await _has_account(talk)
