"""Deleting an owner: refused at once, undoable for 3 days, then gone everywhere (A8)."""

import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import func, select

from ava.content.tables import attachments, ledger_entries, owner_keys, users
from ava.deletion.owners import GRACE_PERIOD, purge_due_deletions
from ava.entries.file_store import FileStore
from ava.metadata.tables import deletions, requests

from ...conftest import Databases
from ...support.ava_client import CALLER_KEY, add_person, attach_form, ava_client, headers, jpeg


async def _attach(databases: Databases, user_id: uuid.UUID, files_dir: Path | None = None) -> int:
    async with ava_client(databases.app, files_dir=files_dir) as client:
        response = await client.post(
            "/v1/attachments",
            data=attach_form(user_id),
            files={"file": ("r.jpg", jpeg(), "image/jpeg")},
            headers=headers(),
        )
    return response.status_code


async def _ask_to_delete(databases: Databases, user_id: uuid.UUID) -> None:
    async with ava_client(databases.app) as client:
        response = await client.post(
            "/v1/deletions",
            json={"owner_kind": "user", "owner_id": str(user_id)},
            headers={"X-Caller-Key": CALLER_KEY},
        )
    assert response.status_code == 200


async def test_a_user_asking_to_be_deleted_is_refused_at_once(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    await _ask_to_delete(databases, user_id)
    assert await _attach(databases, user_id) == 404


async def test_a_deletion_can_be_undone_during_the_grace_period(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    await _ask_to_delete(databases, user_id)
    async with ava_client(databases.app) as client:
        response = await client.delete(
            f"/v1/deletions/user/{user_id}", headers={"X-Caller-Key": CALLER_KEY}
        )
    assert response.status_code == 200
    assert await _attach(databases, user_id) == 200


async def test_a_pending_deletion_says_until_when(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    path = f"/v1/deletions/user/{user_id}"
    async with ava_client(databases.app) as client:
        before = await client.get(path, headers={"X-Caller-Key": CALLER_KEY})
        await _ask_to_delete(databases, user_id)
        during = await client.get(path, headers={"X-Caller-Key": CALLER_KEY})
    assert before.json() == {"delete_after": None, "keeps_payment_records": False}
    assert during.json()["delete_after"] is not None


async def test_nothing_is_deleted_before_the_grace_period_ends(
    databases: Databases, tmp_path: Path
) -> None:
    user_id = await add_person(databases.app)
    await _attach(databases, user_id, tmp_path)
    await _ask_to_delete(databases, user_id)
    just_before = datetime.now(UTC) + GRACE_PERIOD - timedelta(minutes=1)
    run = await purge_due_deletions(databases.owner, just_before, FileStore(tmp_path))
    assert run.deleted == []
    assert len(list(tmp_path.rglob("*.sealed"))) == 1


async def test_after_the_grace_period_everything_of_the_user_is_gone(
    databases: Databases, tmp_path: Path
) -> None:
    user_id = await add_person(databases.app)
    await _attach(databases, user_id, tmp_path)
    await _ask_to_delete(databases, user_id)
    just_after = datetime.now(UTC) + GRACE_PERIOD + timedelta(minutes=1)
    run = await purge_due_deletions(databases.owner, just_after, FileStore(tmp_path))
    assert len(run.deleted) == 1
    assert not list(tmp_path.rglob("*.sealed"))
    async with databases.owner.connect() as connection:
        remaining = {
            table.name: await connection.scalar(select(func.count()).select_from(table))
            for table in (users, attachments, ledger_entries, owner_keys, requests)
        }
        deletion_rows = await connection.scalar(select(func.count()).select_from(deletions))
    assert remaining == {
        "users": 0,
        "attachments": 0,
        "ledger_entries": 0,
        "owner_keys": 0,
        "requests": 0,
    }
    assert deletion_rows == 1
