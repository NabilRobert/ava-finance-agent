"""Who asked for a deletion (D91, bugs 74 and 75). A person's own request withdraws their
consent (D35): neither the admin's Unblock nor their Undo cancels it, only the person's
/undo."""

import base64
from datetime import UTC, datetime, timedelta

import httpx
from sqlalchemy import update

from ava.api_people_list import PERSON_ASKED
from ava.blocked_list import blocked_list_key
from ava.content.tables import users
from ava.deletion import pending_deadline, request_deletion
from ava.metadata.records import Owner
from ava.metadata.vocabulary import ApprovalStatus, OwnerKind
from tests.ava_client import CALLER_KEY, MASTER_KEY, add_person, admin_headers, ava_client
from tests.conftest import Databases

KEY = blocked_list_key(base64.b64decode(MASTER_KEY))
AFTER_THE_BLOCK = timedelta(days=8)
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
