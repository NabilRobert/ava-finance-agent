"""A sheet someone switched off stays off after a restore (src/ava/sheet/restore.py): the
"off" goes on the deletion list, and `deletions-reapply` switches off again a restored
connection from before it. One connected again after the off is left alone."""

import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import delete, func, select

from ava.content.asset_tables import feature_choices
from ava.content.sheet_tables import sheet_connections
from ava.deletion_list import export_deleted, plan_reapply, reapply_deleted
from ava.file_store import FileStore
from ava.metadata.vocabulary import AgreementChannel, Feature
from tests.conftest import Databases
from tests.sheet_fakes import FakeSheets
from tests.sheet_people import connect_person

SHEET_FEATURES = (Feature.GOOGLE_SHEET, Feature.GOOGLE_SHEET_ENTRIES)


async def _choose(databases: Databases, user_id: uuid.UUID, is_on: bool, at: datetime) -> None:
    async with databases.owner.begin() as connection:
        for feature in SHEET_FEATURES:
            await connection.execute(
                feature_choices.insert().values(
                    choice_id=uuid.uuid4(), user_id=user_id, feature=feature, is_on=is_on,
                    notice_version=1, channel=AgreementChannel.WEB, chosen_at=at,
                )
            )  # fmt: skip


async def _connection_count(databases: Databases, user_id: uuid.UUID) -> int:
    async with databases.owner.connect() as connection:
        query = select(func.count()).where(sheet_connections.c.user_id == user_id)
        return await connection.scalar(query) or 0


async def _newest_is_on(databases: Databases, user_id: uuid.UUID, feature: Feature) -> bool:
    async with databases.owner.connect() as connection:
        return bool(
            await connection.scalar(
                select(feature_choices.c.is_on)
                .where(feature_choices.c.user_id == user_id, feature_choices.c.feature == feature)
                .order_by(feature_choices.c.chosen_at.desc())
                .limit(1)
            )
        )


async def _switched_off_then_restored(databases: Databases, tmp_path: Path) -> uuid.UUID:
    """On, then off (listed), then a backup from before the off comes back: the off choice
    is gone and the connection is back."""
    now = datetime.now(UTC)
    person = await connect_person(databases.owner, FakeSheets())
    await _choose(databases, person.user_id, is_on=True, at=now - timedelta(hours=2))
    await _choose(databases, person.user_id, is_on=False, at=now - timedelta(hours=1))
    await export_deleted(databases.owner, tmp_path / "deleted-owners.txt")
    async with databases.owner.begin() as connection:  # the restore
        await connection.execute(
            delete(feature_choices).where(
                feature_choices.c.user_id == person.user_id, feature_choices.c.is_on.is_(False)
            )
        )
    return person.user_id


async def test_reapply_switches_off_a_sheet_a_restore_brought_back(
    databases: Databases, tmp_path: Path
) -> None:
    user_id = await _switched_off_then_restored(databases, tmp_path)
    list_file = tmp_path / "deleted-owners.txt"
    assert f"sheet:{user_id}:" in list_file.read_text()
    plan = await plan_reapply(databases.owner, list_file)
    assert [person for person, _ in plan.restored_sheets] == [user_id]
    await reapply_deleted(databases.owner, plan, FileStore(tmp_path / "files"))
    assert await _connection_count(databases, user_id) == 0
    for feature in SHEET_FEATURES:
        assert not await _newest_is_on(databases, user_id, feature)


async def test_a_sheet_connected_again_after_the_off_is_left_alone(
    databases: Databases, tmp_path: Path
) -> None:
    user_id = await _switched_off_then_restored(databases, tmp_path)
    await _choose(databases, user_id, is_on=True, at=datetime.now(UTC))  # on again, later
    plan = await plan_reapply(databases.owner, tmp_path / "deleted-owners.txt")
    assert plan.restored_sheets == []
    assert await _connection_count(databases, user_id) == 1
