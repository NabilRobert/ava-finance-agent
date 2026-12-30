"""Who asked for a deletion (D91, bugs 74 and 75). A person's own request withdraws their
consent (D35): neither the admin's Unblock nor their Undo cancels it, only the person's
/undo. And the daily purge deletes no one whose deletion was cancelled after it read the
day's list, even by an Unblock racing it."""

import asyncio
import base64
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.api.people_list import PERSON_ASKED
from ava.content.tables import users
from ava.deletion import owners as deletion
from ava.deletion.blocked_list import blocked_list_key
from ava.deletion.owners import (
    GRACE_PERIOD,
    DeletionLists,
    pending_deadline,
    purge_due_deletions,
    request_deletion,
)
from ava.entries.file_store import FileStore
from ava.metadata.records import Owner
from ava.metadata.vocabulary import ApprovalStatus, OwnerKind
from ava.people.approvals import block_person, unblock_person

from ...conftest import Databases
from ...support.ava_client import CALLER_KEY, MASTER_KEY, add_person, admin_headers, ava_client

KEY = blocked_list_key(base64.b64decode(MASTER_KEY))
AFTER_THE_BLOCK = timedelta(days=8)
BLOCK_WAVE = 20
LOCK_WAIT = 0.3  # seconds: long enough for a waiting transaction to be seen waiting


async def _approved_person(databases: Databases) -> Owner:
    user_id = await add_person(databases.app)
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users)
            .where(users.c.user_id == user_id)
            .values(approval_status=ApprovalStatus.APPROVED)
        )
    return Owner(kind=OwnerKind.USER, owner_id=user_id)


async def _asked_themselves(databases: Databases, owner: Owner) -> datetime:
    async with databases.app.begin() as connection:
        return await request_deletion(connection, owner, datetime.now(UTC))


async def _pending(databases: Databases, owner: Owner) -> datetime | None:
    async with databases.app.connect() as connection:
        return await pending_deadline(connection, owner)


async def _exists(databases: Databases, owner: Owner) -> bool:
    async with databases.owner.connect() as connection:
        found = await connection.scalar(
            select(users.c.user_id).where(users.c.user_id == owner.owner_id)
        )
    return found is not None


async def _admin(client: httpx.AsyncClient, owner: Owner, method: str, action: str) -> int:
    path = f"/v1/admin/people/{owner.owner_id}/{action}"
    answer = await client.request(method, path, json={}, headers=admin_headers())
    return answer.status_code


async def test_unblock_keeps_a_deletion_the_person_asked_for(databases: Databases) -> None:
    owner = await _approved_person(databases)
    asked = await _asked_themselves(databases, owner)
    async with ava_client(databases.app) as client:
        await _admin(client, owner, "POST", "block")
        unblocked = await _admin(client, owner, "POST", "unblock")
    assert unblocked == httpx.codes.OK
    assert await _pending(databases, owner) == asked


async def test_the_person_can_still_undo_their_own_deletion_after_an_unblock(
    databases: Databases,
) -> None:
    owner = await _approved_person(databases)
    await _asked_themselves(databases, owner)
    async with ava_client(databases.app) as client:
        await _admin(client, owner, "POST", "block")
        await _admin(client, owner, "POST", "unblock")
        path = f"/v1/deletions/user/{owner.owner_id}"
        undone = await client.delete(path, headers={"X-Caller-Key": CALLER_KEY})
    assert undone.status_code == httpx.codes.OK
    assert await _pending(databases, owner) is None


async def test_the_admins_undo_refuses_a_deletion_the_person_asked_for(
    databases: Databases,
) -> None:
    owner = await _approved_person(databases)
    await _asked_themselves(databases, owner)
    async with ava_client(databases.app) as client:
        path = f"/v1/admin/people/{owner.owner_id}/deletion"
        refused = await client.delete(path, headers=admin_headers())
    assert (refused.status_code, refused.json()["detail"]) == (409, PERSON_ASKED)
    assert await _pending(databases, owner) is not None


async def test_unblock_cancels_the_deletion_its_block_scheduled(databases: Databases) -> None:
    owner = await _approved_person(databases)
    async with ava_client(databases.app) as client:
        await _admin(client, owner, "POST", "block")
        await _admin(client, owner, "POST", "unblock")
    assert await _pending(databases, owner) is None


async def test_unblock_leaves_a_deletion_the_admin_asked_for(databases: Databases) -> None:
    owner = await _approved_person(databases)
    async with ava_client(databases.app) as client:
        await _admin(client, owner, "POST", "block")
        await _admin(client, owner, "POST", "deletion")  # "delete sooner"
        await _admin(client, owner, "POST", "unblock")
        undone = await _admin(client, owner, "DELETE", "deletion")  # the admin's own Undo
    assert undone == httpx.codes.OK
    assert await _pending(databases, owner) is None


async def test_the_people_list_says_when_the_person_asked_themselves(
    databases: Databases,
) -> None:
    owner = await _approved_person(databases)
    await _asked_themselves(databases, owner)
    async with ava_client(databases.app) as client:
        listed = await client.get("/v1/admin/people", headers=admin_headers())
    [row] = [row for row in listed.json()["people"] if row["user_id"] == str(owner.owner_id)]
    assert row["deletion_requested_by"] == "person"


async def test_an_unblock_after_the_purge_read_the_list_keeps_the_person(
    databases: Databases, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    owner = await _approved_person(databases)
    async with databases.app.begin() as connection:
        await block_person(connection, owner.owner_id, datetime.now(UTC))
    read_due = deletion._due  # pyright: ignore[reportPrivateUsage]

    async def due_then_unblocked(connection: AsyncConnection, now: datetime) -> list[Owner]:
        due = await read_due(connection, now)
        async with databases.app.begin() as admin:
            await unblock_person(admin, owner.owner_id)
        return due

    monkeypatch.setattr(deletion, "_due", due_then_unblocked)
    later = datetime.now(UTC) + AFTER_THE_BLOCK
    run = await purge_due_deletions(
        databases.owner, later, FileStore(tmp_path), lists=DeletionLists(KEY)
    )
    assert (run.deleted, await _exists(databases, owner)) == ([], True)


async def test_an_unblock_during_the_deletion_waits_and_then_finds_nobody(
    databases: Databases,
) -> None:
    """Unblock takes the pending row's lock before the person's, as the purge does, so it
    waits for the purge rather than deadlock with it."""
    owner = await _approved_person(databases)
    async with databases.app.begin() as connection:
        await block_person(connection, owner.owner_id, datetime.now(UTC) - AFTER_THE_BLOCK)
    now = datetime.now(UTC)
    async with databases.owner.begin() as purge:
        assert await deletion._lock_if_still_due(purge, owner, now)  # pyright: ignore[reportPrivateUsage]

        async def unblock() -> bool:
            async with databases.app.begin() as admin:
                return await unblock_person(admin, owner.owner_id)

        waiting = asyncio.create_task(unblock())
        await asyncio.sleep(LOCK_WAIT)
        assert not waiting.done()
        await deletion._delete_owner(purge, owner, now, DeletionLists(KEY))  # pyright: ignore[reportPrivateUsage]
    assert await waiting is False
    assert not await _exists(databases, owner)


async def test_a_persons_undo_after_the_purge_read_the_list_keeps_them(
    databases: Databases, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    owner = await _approved_person(databases)
    async with databases.app.begin() as connection:
        await request_deletion(connection, owner, datetime.now(UTC) - 2 * GRACE_PERIOD)
    read_due = deletion._due  # pyright: ignore[reportPrivateUsage]

    async def due_then_undone(connection: AsyncConnection, now: datetime) -> list[Owner]:
        due = await read_due(connection, now)
        async with databases.app.begin() as person:
            await deletion.cancel_deletion(person, owner)
        return due

    monkeypatch.setattr(deletion, "_due", due_then_undone)
    run = await purge_due_deletions(databases.owner, datetime.now(UTC), FileStore(tmp_path))
    assert (run.deleted, await _exists(databases, owner)) == ([], True)


async def test_a_persons_request_goes_before_a_wave_of_blocks(
    databases: Databases, tmp_path: Path
) -> None:
    """20 Blocks on day 0 are due on day 7, two a day; a request made on day 5 is due on day
    8 and goes that day, not after the Blocks (N8)."""
    day_0 = datetime.now(UTC) - timedelta(days=30)
    for _ in range(BLOCK_WAVE):
        blocked = await _approved_person(databases)
        async with databases.app.begin() as connection:
            await block_person(connection, blocked.owner_id, day_0)
    owner = await _approved_person(databases)
    async with databases.app.begin() as connection:
        deadline = await request_deletion(connection, owner, day_0 + timedelta(days=5))
    files = FileStore(tmp_path)
    for days in (7, 8):
        a_minute_in = day_0 + timedelta(days=days, minutes=1)
        await purge_due_deletions(databases.owner, a_minute_in, files, lists=DeletionLists(KEY))
    assert deadline == day_0 + timedelta(days=8)
    assert not await _exists(databases, owner)
