"""After a restore, `deletions-reapply` takes back everything a holdings deletion took (D57,
D61): the holdings, the person's own kinds and their holding drafts, as `delete_holdings_now`
does, and leaves what the person made since."""

import uuid
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from sqlalchemy import Table, delete, func, select

from ava.content.asset_tables import (
    custom_holding_kinds,
    holding_deletions,
    holding_drafts,
    holdings,
)
from ava.deletion.restore_list import export_deleted, plan_reapply, reapply_deleted
from ava.entries.file_store import FileStore
from ava.holdings.deletion import delete_holdings_now, request_deletion
from tests.conftest import Databases
from tests.support.ava_client import add_person
from tests.support.holding_fixtures import deletion_due_in

BEFORE_THE_DELETION = timedelta(days=5)
AFTER_THE_DELETION = timedelta(minutes=1)


async def _add_kind_holding_and_draft(
    databases: Databases, user_id: uuid.UUID, made_at: datetime
) -> None:
    kind_id = uuid.uuid4()
    async with databases.owner.begin() as connection:
        await connection.execute(
            custom_holding_kinds.insert().values(
                kind_id=kind_id, user_id=user_id, name=f"Jam {made_at:%H%M%S%f}",
                side="owned", colour="blue", icon="watch", created_at=made_at,
            )
        )  # fmt: skip
        await connection.execute(
            holdings.insert().values(
                holding_id=uuid.uuid4(), user_id=user_id, side="owned", kind="other",
                name="Jam", unit="IDR", added_on=date(2026, 12, 1), created_at=made_at,
                custom_kind_id=kind_id,
            )
        )  # fmt: skip
        await connection.execute(
            holding_drafts.insert().values(
                draft_id=uuid.uuid4(), request_id=uuid.uuid4(), user_id=user_id,
                side="owned", kind=None, name="Jam draft", unit="IDR",
                amount_minor=900_000, on_day=date(2026, 12, 1), created_at=made_at,
            )
        )  # fmt: skip


async def _count(databases: Databases, table: Table, user_id: uuid.UUID) -> int:
    async with databases.owner.connect() as connection:
        query = select(func.count()).select_from(table).where(table.c.user_id == user_id)  # type: ignore[attr-defined]
        return await connection.scalar(query) or 0


async def _deleted_then_restored(databases: Databases, tmp_path: Path) -> uuid.UUID:
    """Holdings deleted by the owner job, then a backup from before the request restored,
    and one more of each made after the deletion."""
    # Times are read here, not at import: the full suite may reach this test minutes later.
    before = datetime.now(UTC) - BEFORE_THE_DELETION
    user_id = await add_person(databases.app)
    await _add_kind_holding_and_draft(databases, user_id, before)
    async with databases.owner.begin() as connection:
        await request_deletion(connection, user_id, datetime.now(UTC))
    await deletion_due_in(databases.owner, user_id, -timedelta(seconds=1))
    assert await delete_holdings_now(databases.owner, user_id, datetime.now(UTC))
    list_file = tmp_path / "deleted-owners.txt"
    await export_deleted(databases.owner, list_file)
    await _add_kind_holding_and_draft(databases, user_id, before)  # the restore
    async with databases.owner.begin() as connection:
        await connection.execute(
            delete(holding_deletions).where(holding_deletions.c.user_id == user_id)
        )
    since = datetime.now(UTC) + AFTER_THE_DELETION
    await _add_kind_holding_and_draft(databases, user_id, since)  # made after the deletion
    plan = await plan_reapply(databases.owner, list_file)
    await reapply_deleted(databases.owner, plan, FileStore(tmp_path / "files"))
    return user_id


async def test_reapply_takes_back_restored_holdings_kinds_and_drafts(
    databases: Databases, tmp_path: Path
) -> None:
    user_id = await _deleted_then_restored(databases, tmp_path)
    counts = [
        await _count(databases, table, user_id)
        for table in (holdings, custom_holding_kinds, holding_drafts)
    ]
    assert counts == [1, 1, 1]  # only what was made since the deletion
