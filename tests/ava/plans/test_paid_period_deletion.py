"""A person's paid periods go with them (D129): on deletion, and again when a restore from
before their deletion brings them back and the deletion list is re-applied."""

import uuid
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from sqlalchemy import delete, func, select

from ava.content.plan_tables import paid_periods
from ava.content.tables import users
from ava.deletion.owners import delete_owner_now
from ava.deletion.restore_list import export_deleted, plan_reapply, reapply_deleted
from ava.entries.file_store import FileStore
from ava.metadata.records import Owner
from ava.metadata.tables import deletions
from ava.metadata.vocabulary import OwnerKind

from ...conftest import Databases
from ...support.ava_client import add_person
from ...support.plans import add_paid_period

MARCH = (date(2027, 3, 1), date(2027, 3, 31))


async def _periods_of(databases: Databases, user_id: uuid.UUID) -> int:
    async with databases.owner.connect() as connection:
        count = await connection.scalar(
            select(func.count()).select_from(paid_periods).where(paid_periods.c.user_id == user_id)
        )
    return count or 0


async def test_deleting_a_person_deletes_their_paid_periods(
    databases: Databases, tmp_path: Path
) -> None:
    leaving, staying = await add_person(databases.app), await add_person(databases.app)
    for user_id in (leaving, staying):
        await add_paid_period(databases, user_id, *MARCH)
    owner = Owner(kind=OwnerKind.USER, owner_id=leaving)
    await delete_owner_now(databases.owner, owner, datetime.now(UTC), FileStore(tmp_path))
    assert (await _periods_of(databases, leaving), await _periods_of(databases, staying)) == (0, 1)


async def test_a_restored_persons_paid_periods_are_deleted_again(
    databases: Databases, tmp_path: Path
) -> None:
    files, list_file = FileStore(tmp_path / "files"), tmp_path / "deleted-owners.txt"
    owner = Owner(kind=OwnerKind.USER, owner_id=await add_person(databases.app))
    await delete_owner_now(databases.owner, owner, datetime.now(UTC), files)
    await export_deleted(databases.owner, list_file)
    async with databases.owner.begin() as connection:  # a backup from before the deletion
        joined = datetime.now(UTC) - timedelta(days=60)
        await connection.execute(users.insert().values(user_id=owner.owner_id, created_at=joined))
        await connection.execute(delete(deletions).where(deletions.c.owner_id == owner.owner_id))
    await add_paid_period(databases, owner.owner_id, *MARCH)
    await reapply_deleted(databases.owner, await plan_reapply(databases.owner, list_file), files)
    assert await _periods_of(databases, owner.owner_id) == 0
