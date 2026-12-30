"""`ava deletions-reapply` after a restore (run_reapply, D38 rule 9): without --yes it
shows who came back and deletes nobody; with it, it deletes them again."""

import uuid
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import delete, func, select

from ava.content.tables import users
from ava.deletion.owner_jobs import run_reapply
from ava.deletion.owners import delete_owner_now
from ava.deletion.restore_list import export_deleted
from ava.entries.file_store import FileStore
from ava.metadata.records import Owner
from ava.metadata.tables import deletions
from ava.metadata.vocabulary import OwnerKind
from ava.settings import AvaSettings

from ...conftest import Databases
from ...support.ava_client import CALLER_KEY, MASTER_KEY, add_person


async def _restored_after_leaving(
    databases: Databases, tmp_path: Path
) -> tuple[Owner, AvaSettings]:
    """Someone deleted and listed, then brought back by restoring an older backup."""
    settings = AvaSettings(
        caller_key=CALLER_KEY,
        master_key=MASTER_KEY,
        owner_database_url=databases.owner.url.render_as_string(hide_password=False),
        files_dir=tmp_path / "files",
        deletion_list=tmp_path / "deleted-owners.txt",
    )
    owner = Owner(kind=OwnerKind.USER, owner_id=await add_person(databases.app))
    await delete_owner_now(databases.owner, owner, datetime.now(UTC), FileStore(settings.files_dir))
    await export_deleted(databases.owner, settings.deletion_list)
    async with databases.owner.begin() as connection:  # the restore
        await connection.execute(
            users.insert().values(user_id=owner.owner_id, created_at=datetime.now(UTC))
        )
        await connection.execute(delete(deletions).where(deletions.c.owner_id == owner.owner_id))
    return owner, settings


async def _is_present(databases: Databases, user_id: uuid.UUID) -> bool:
    async with databases.owner.connect() as connection:
        found = await connection.scalar(
            select(func.count()).select_from(users).where(users.c.user_id == user_id)
        )
    return found == 1


async def test_without_confirming_it_shows_who_came_back_and_deletes_nobody(
    databases: Databases, tmp_path: Path
) -> None:
    owner, settings = await _restored_after_leaving(databases, tmp_path)

    run = await run_reapply(settings, is_confirmed=False)

    assert run.plan.restored == [owner]
    assert (run.deleted, run.postponed) == (0, 0)
    assert await _is_present(databases, owner.owner_id)


async def test_once_confirmed_it_deletes_them_again(databases: Databases, tmp_path: Path) -> None:
    owner, settings = await _restored_after_leaving(databases, tmp_path)

    run = await run_reapply(settings, is_confirmed=True)

    assert run.plan.restored == [owner]
    assert run.deleted == 1
    assert not await _is_present(databases, owner.owner_id)
