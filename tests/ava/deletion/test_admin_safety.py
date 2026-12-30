"""The admin's safety tools (D91): Block deletes the account 7 days later unless the admin
unblocks it; Delete data starts the usual grace with Undo; none of them work on the admin's
own account, and a blocked person can't undo their own deletion."""

import base64
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest
from sqlalchemy import select, update

from ava.content.tables import users
from ava.deletion.blocked_list import blocked_list_key
from ava.deletion.owners import BLOCK_GRACE, GRACE_PERIOD, DeletionLists, purge_due_deletions
from ava.entries.file_store import FileStore
from ava.metadata.vocabulary import ApprovalStatus

from ...conftest import Databases
from ...support.ava_client import CALLER_KEY, MASTER_KEY, add_person, admin_headers, ava_client

DAY = timedelta(days=1)
KEY = blocked_list_key(base64.b64decode(MASTER_KEY))
SLACK = timedelta(minutes=5)  # between the route's clock and the test's


async def _person(databases: Databases) -> uuid.UUID:
    user_id = await add_person(databases.app)
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users)
            .where(users.c.user_id == user_id)
            .values(approval_status=ApprovalStatus.APPROVED)
        )
    return user_id


async def _status(databases: Databases, user_id: uuid.UUID) -> str | None:
    async with databases.owner.connect() as connection:
        return await connection.scalar(
            select(users.c.approval_status).where(users.c.user_id == user_id)
        )


async def _due(client: httpx.AsyncClient, user_id: uuid.UUID) -> datetime | None:
    found = await client.get(f"/v1/deletions/user/{user_id}", headers={"X-Caller-Key": CALLER_KEY})
    deadline = found.json()["delete_after"]
    return None if deadline is None else datetime.fromisoformat(deadline)


async def _act(
    client: httpx.AsyncClient, user_id: uuid.UUID, action: str, actor: uuid.UUID | None = None
) -> httpx.Response:
    body = {"actor_user_id": str(actor)} if actor else {}
    path = f"/v1/admin/people/{user_id}/{action}"
    return await client.post(path, json=body, headers=admin_headers())


def _is_about(deadline: datetime | None, grace: timedelta) -> bool:
    return deadline is not None and abs(deadline - (datetime.now(UTC) + grace)) < SLACK


async def test_a_block_schedules_the_deletion_seven_days_later(databases: Databases) -> None:
    user_id = await _person(databases)
    async with ava_client(databases.app) as client:
        blocked = await _act(client, user_id, "block")
        due = await _due(client, user_id)
    assert blocked.json()["status"] == "blocked"
    assert _is_about(due, BLOCK_GRACE)
    assert datetime.fromisoformat(blocked.json()["delete_after"]) == due


async def test_unblocking_on_day_six_keeps_the_person_approved_with_nothing_pending(
    databases: Databases, tmp_path: Path
) -> None:
    user_id = await _person(databases)
    async with ava_client(databases.app) as client:
        await _act(client, user_id, "block")
        day_six = datetime.now(UTC) + 6 * DAY
        run = await purge_due_deletions(
            databases.owner, day_six, FileStore(tmp_path), lists=DeletionLists(KEY)
        )
        unblocked = await _act(client, user_id, "unblock")
        due = await _due(client, user_id)
    assert (run.deleted, unblocked.status_code, due) == ([], 200, None)
    assert await _status(databases, user_id) == ApprovalStatus.APPROVED


async def test_the_purge_deletes_a_blocked_person_on_day_eight_and_unblock_finds_nobody(
    databases: Databases, tmp_path: Path
) -> None:
    user_id = await _person(databases)
    async with ava_client(databases.app) as client:
        await _act(client, user_id, "block")
        day_eight = datetime.now(UTC) + 8 * DAY
        run = await purge_due_deletions(
            databases.owner, day_eight, FileStore(tmp_path), lists=DeletionLists(KEY)
        )
        unblocked = await _act(client, user_id, "unblock")
    assert [owner.owner_id for owner in run.deleted] == [user_id]
    assert unblocked.status_code == 404


async def test_a_block_keeps_an_earlier_deletion_the_person_asked_for(
    databases: Databases,
) -> None:
    user_id = await _person(databases)
    async with ava_client(databases.app) as client:
        await client.post(
            "/v1/deletions",
            json={"owner_kind": "user", "owner_id": str(user_id)},
            headers={"X-Caller-Key": CALLER_KEY},
        )
        await _act(client, user_id, "block")
        due = await _due(client, user_id)
    assert _is_about(due, GRACE_PERIOD)


async def test_the_admin_deletes_someones_data_and_can_undo_it(databases: Databases) -> None:
    user_id = await _person(databases)
    async with ava_client(databases.app) as client:
        asked = await _act(client, user_id, "deletion")
        due = await _due(client, user_id)
        undone = await client.delete(
            f"/v1/admin/people/{user_id}/deletion", headers=admin_headers()
        )
        after_undo = await _due(client, user_id)
    assert (asked.status_code, undone.status_code, after_undo) == (200, 200, None)
    assert _is_about(due, GRACE_PERIOD)


async def test_deleting_a_blocked_person_comes_sooner_and_has_no_undo(
    databases: Databases,
) -> None:
    user_id = await _person(databases)
    async with ava_client(databases.app) as client:
        await _act(client, user_id, "block")
        await _act(client, user_id, "deletion")
        due = await _due(client, user_id)
        undone = await client.delete(
            f"/v1/admin/people/{user_id}/deletion", headers=admin_headers()
        )
        still_due = await _due(client, user_id)
    assert _is_about(due, GRACE_PERIOD)
    assert (undone.status_code, still_due) == (409, due)


async def test_a_blocked_person_can_not_undo_the_deletion_their_block_scheduled(
    databases: Databases,
) -> None:
    user_id = await _person(databases)
    async with ava_client(databases.app) as client:
        await _act(client, user_id, "block")
        undone = await client.delete(
            f"/v1/deletions/user/{user_id}", headers={"X-Caller-Key": CALLER_KEY}
        )
        due = await _due(client, user_id)
    assert undone.status_code == 404
    assert _is_about(due, BLOCK_GRACE)


@pytest.mark.parametrize("action", ["block", "unblock", "deletion"])
async def test_the_admin_can_not_act_on_their_own_account(
    databases: Databases, action: str
) -> None:
    admin_id = await _person(databases)
    async with ava_client(databases.app) as client:
        refused = await _act(client, admin_id, action, actor=admin_id)
        due = await _due(client, admin_id)
    assert refused.status_code == 409
    assert "own account" in refused.json()["detail"]
    assert (await _status(databases, admin_id), due) == (ApprovalStatus.APPROVED, None)


async def test_the_daily_cap_holds_for_blocked_people_too(
    databases: Databases, tmp_path: Path
) -> None:
    async with ava_client(databases.app) as client:
        for _ in range(3):
            await _act(client, await _person(databases), "block")
    day_eight = datetime.now(UTC) + 8 * DAY
    run = await purge_due_deletions(
        databases.owner, day_eight, FileStore(tmp_path), lists=DeletionLists(KEY)
    )
    assert (len(run.deleted), run.still_due) == (2, 1)


async def test_the_people_list_shows_who_is_blocked_and_when_they_go(
    databases: Databases,
) -> None:
    kept, blocked = await _person(databases), await _person(databases)
    async with ava_client(databases.app) as client:
        await _act(client, blocked, "block")
        listed = (await client.get("/v1/admin/people", headers=admin_headers())).json()
    shown = {person["user_id"]: person for person in listed["people"]}
    assert (shown[str(kept)]["status"], shown[str(kept)]["delete_after"]) == ("approved", None)
    assert shown[str(blocked)]["status"] == "blocked"
    assert _is_about(datetime.fromisoformat(shown[str(blocked)]["delete_after"]), BLOCK_GRACE)


@pytest.mark.parametrize(
    ("method", "action"),
    [("POST", "unblock"), ("POST", "deletion"), ("DELETE", "deletion")],
)
async def test_the_new_routes_need_the_admin_key(
    databases: Databases, method: str, action: str
) -> None:
    async with ava_client(databases.app) as client:
        answer = await client.request(
            method,
            f"/v1/admin/people/{uuid.uuid4()}/{action}",
            headers={"X-Caller-Key": CALLER_KEY},
        )
    assert answer.status_code == 401
