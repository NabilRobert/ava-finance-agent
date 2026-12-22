"""The deletion list (D38, rule 9): it only grows, and re-applying it after a restore
deletes again whoever the restore brought back."""

import stat
import uuid
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import delete, func, select

from ava.content.tables import users
from ava.deletion.owners import delete_owner_now, request_deletion
from ava.deletion.restore_list import (
    DeletionListError,
    export_deleted,
    plan_reapply,
    read_deleted,
    reapply_deleted,
)
from ava.entries.file_store import FileStore
from ava.metadata.records import Owner
from ava.metadata.tables import deletions
from ava.metadata.vocabulary import OwnerKind
from tests.conftest import Databases
from tests.support.ava_client import add_person


async def _deleted_person(databases: Databases, files: FileStore) -> Owner:
    owner = Owner(kind=OwnerKind.USER, owner_id=await add_person(databases.app))
    await delete_owner_now(databases.owner, owner, datetime.now(UTC), files)
    return owner


async def _restore_from_before(databases: Databases, owner: Owner) -> None:
    """What restoring a backup taken before their deletion looks like: they're back,
    and the database has no record of deleting them."""
    async with databases.owner.begin() as connection:
        await connection.execute(
            users.insert().values(user_id=owner.owner_id, created_at=datetime.now(UTC))
        )
        await connection.execute(delete(deletions).where(deletions.c.owner_id == owner.owner_id))


async def _is_present(databases: Databases, user_id: uuid.UUID) -> bool:
    async with databases.owner.connect() as connection:
        count = await connection.scalar(
            select(func.count()).select_from(users).where(users.c.user_id == user_id)
        )
    return count == 1


async def test_a_restored_person_is_deleted_again(databases: Databases, tmp_path: Path) -> None:
    files, list_file = FileStore(tmp_path / "files"), tmp_path / "deleted-owners.txt"
    left = await _deleted_person(databases, files)
    stayed = await add_person(databases.app)
    await export_deleted(databases.owner, list_file)
    await _restore_from_before(databases, left)
    plan = await plan_reapply(databases.owner, list_file)
    deleted = await reapply_deleted(databases.owner, plan, files)
    assert (plan.listed, deleted) == (1, 1)
    assert not await _is_present(databases, left.owner_id)
    assert await _is_present(databases, stayed)


async def test_reapplying_with_nothing_restored_changes_nothing(
    databases: Databases, tmp_path: Path
) -> None:
    files, list_file = FileStore(tmp_path / "files"), tmp_path / "deleted-owners.txt"
    await _deleted_person(databases, files)
    await export_deleted(databases.owner, list_file)
    plan = await plan_reapply(databases.owner, list_file)
    deleted = await reapply_deleted(databases.owner, plan, files)
    async with databases.owner.connect() as connection:
        recorded = await connection.scalar(select(func.count()).select_from(deletions))
    assert deleted == 0
    assert recorded == 1


async def test_the_list_keeps_owners_the_database_no_longer_knows(
    databases: Databases, tmp_path: Path
) -> None:
    list_file = tmp_path / "deleted-owners.txt"
    from_an_older_server = f"business:{uuid.uuid4()}"
    list_file.write_text(f"{from_an_older_server}\n")
    deleted = await _deleted_person(databases, FileStore(tmp_path / "files"))
    count = await export_deleted(databases.owner, list_file)
    lines = list_file.read_text().splitlines()
    assert count == 2
    assert lines == sorted([from_an_older_server, f"user:{deleted.owner_id}"])
    assert stat.S_IMODE(list_file.stat().st_mode) == 0o640


def test_a_line_that_isnt_an_owner_stops_the_read(tmp_path: Path) -> None:
    list_file = tmp_path / "deleted-owners.txt"
    list_file.write_text(f"user:{uuid.uuid4()}\nsomeone@example.com\n")
    with pytest.raises(DeletionListError, match="line 2"):
        read_deleted(list_file)


def test_no_list_yet_means_nobody_to_reapply(tmp_path: Path) -> None:
    assert read_deleted(tmp_path / "missing.txt") == []


async def test_a_listed_person_alive_with_no_deletion_pending_is_flagged(
    databases: Databases, tmp_path: Path
) -> None:
    files, list_file = FileStore(tmp_path / "files"), tmp_path / "deleted-owners.txt"
    genuine = await _deleted_person(databases, files)
    await _restore_from_before(databases, genuine)
    async with databases.owner.begin() as connection:
        await request_deletion(connection, genuine, datetime.now(UTC))  # pending in the backup
    planted = Owner(kind=OwnerKind.USER, owner_id=await add_person(databases.app))
    list_file.write_text(f"user:{genuine.owner_id}\nuser:{planted.owner_id}\n")
    plan = await plan_reapply(databases.owner, list_file)
    assert len(plan.restored) == 2
    assert plan.unexpected == [planted]
    assert await _is_present(databases, planted.owner_id)  # planning deletes nobody
