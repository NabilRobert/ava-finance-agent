"""A switch someone turned off stays off after a restore (src/ava/sheet/restore.py): each
"off" of assets, the sheet or its Catatan tabs goes on the deletion list, and
`deletions-reapply` switches off again a restored "on" from before it, with what that
switch ends. One switched on again after the off is left alone.

The restore is simulated by deleting the "off" choice, as an older backup wouldn't have it.
"""

import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import delete, func, select, update

from ava.content.asset_tables import feature_choices
from ava.content.sheet_tables import sheet_connections
from ava.deletion.restore_list import ReapplyPlan, export_deleted, plan_reapply, reapply_deleted
from ava.entries.file_store import FileStore
from ava.holdings.worth_store import is_switched_on
from ava.metadata.vocabulary import AgreementChannel, Feature
from ava.sheet.render import SheetParts, render_parts
from ava.sheet.render.view import SheetView
from ava.sheet.update import update_sheet
from tests.ava.sheet.test_sheet_entries import add_entry
from tests.conftest import Databases
from tests.support.sheet_fakes import FakeSheets
from tests.support.sheet_people import connect_person, services_for

SHEET_FEATURES = (Feature.GOOGLE_SHEET, Feature.GOOGLE_SHEET_ENTRIES)
LIST_FILE = "deleted-owners.txt"


async def _choose(
    databases: Databases,
    user_id: uuid.UUID,
    features: tuple[Feature, ...],
    is_on: bool,
    at: datetime,
) -> None:
    async with databases.owner.begin() as connection:
        for feature in features:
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


async def _is_on(databases: Databases, user_id: uuid.UUID, feature: Feature) -> bool:
    async with databases.owner.connect() as connection:
        return await is_switched_on(connection, user_id, feature)


async def _switched_off_then_restored(
    databases: Databases, tmp_path: Path, off: Feature, sheets: FakeSheets | None = None
) -> uuid.UUID:
    """Assets, the sheet and Catatan on; then `off` switched off (listed); then a backup
    from before the off comes back: the off choice is gone."""
    later = datetime.now(UTC) + timedelta(minutes=1)
    person = await connect_person(databases.owner, sheets or FakeSheets())
    await _choose(databases, person.user_id, SHEET_FEATURES, is_on=True, at=later)
    await _choose(databases, person.user_id, (off,), is_on=False, at=later + timedelta(minutes=1))
    await export_deleted(databases.owner, tmp_path / LIST_FILE)
    async with databases.owner.begin() as connection:  # the restore
        await connection.execute(
            delete(feature_choices).where(
                feature_choices.c.user_id == person.user_id, feature_choices.c.is_on.is_(False)
            )
        )
    return person.user_id


async def _reapply(databases: Databases, tmp_path: Path) -> ReapplyPlan:
    plan = await plan_reapply(databases.owner, tmp_path / LIST_FILE)
    await reapply_deleted(databases.owner, plan, FileStore(tmp_path / "files"))
    return plan


async def test_reapply_switches_off_a_sheet_a_restore_brought_back(
    databases: Databases, tmp_path: Path
) -> None:
    user_id = await _switched_off_then_restored(databases, tmp_path, Feature.GOOGLE_SHEET)
    assert f"choice:google_sheet:{user_id}:" in (tmp_path / LIST_FILE).read_text()
    plan = await _reapply(databases, tmp_path)
    assert [(feature, person) for feature, person, _ in plan.restored_choices] == [
        (Feature.GOOGLE_SHEET, user_id)
    ]
    assert await _connection_count(databases, user_id) == 0
    for feature in SHEET_FEATURES:
        assert not await _is_on(databases, user_id, feature)


async def test_catatan_switched_off_stays_off_and_the_sheet_stays_connected(
    databases: Databases, tmp_path: Path
) -> None:
    user_id = await _switched_off_then_restored(databases, tmp_path, Feature.GOOGLE_SHEET_ENTRIES)
    async with databases.owner.begin() as connection:  # the backup held a Catatan write
        await connection.execute(
            update(sheet_connections)
            .where(sheet_connections.c.user_id == user_id)
            .values(entries_written_hash=b"written before the off")
        )
    await _reapply(databases, tmp_path)
    assert not await _is_on(databases, user_id, Feature.GOOGLE_SHEET_ENTRIES)
    assert await _is_on(databases, user_id, Feature.GOOGLE_SHEET)
    assert await _connection_count(databases, user_id) == 1
    async with databases.owner.connect() as connection:  # switching on again rewrites them
        written = select(sheet_connections.c.entries_written_hash).where(
            sheet_connections.c.user_id == user_id
        )
        assert await connection.scalar(written) is None


async def test_after_the_restore_the_next_sheet_write_draws_no_catatan(
    databases: Databases, tmp_path: Path
) -> None:
    sheets = FakeSheets()
    off = Feature.GOOGLE_SHEET_ENTRIES
    user_id = await _switched_off_then_restored(databases, tmp_path, off, sheets)
    await _reapply(databases, tmp_path)
    await add_entry(databases, user_id, "Kopi")
    seen: list[SheetView] = []

    def render(view: SheetView) -> SheetParts:
        seen.append(view)
        return render_parts(view)

    await update_sheet(databases.app, services_for(sheets), user_id, datetime.now(UTC), render)
    assert seen and seen[-1].entries is None


async def test_assets_switched_off_stay_off_and_take_the_sheet_with_them(
    databases: Databases, tmp_path: Path
) -> None:
    user_id = await _switched_off_then_restored(databases, tmp_path, Feature.ASSETS)
    await _reapply(databases, tmp_path)
    assert not await _is_on(databases, user_id, Feature.ASSETS)
    assert not await _is_on(databases, user_id, Feature.GOOGLE_SHEET)
    assert await _connection_count(databases, user_id) == 0


@pytest.mark.parametrize("feature", list(Feature))
async def test_a_switch_turned_on_again_after_the_off_is_left_alone(
    databases: Databases, tmp_path: Path, feature: Feature
) -> None:
    user_id = await _switched_off_then_restored(databases, tmp_path, feature)
    on_again = datetime.now(UTC) + timedelta(hours=1)
    await _choose(databases, user_id, (feature,), is_on=True, at=on_again)
    plan = await plan_reapply(databases.owner, tmp_path / LIST_FILE)
    assert plan.restored_choices == []


async def test_an_older_list_s_sheet_line_still_switches_the_sheet_off(
    databases: Databases, tmp_path: Path
) -> None:
    user_id = await _switched_off_then_restored(databases, tmp_path, Feature.GOOGLE_SHEET)
    list_file = tmp_path / LIST_FILE
    older = list_file.read_text().replace("choice:google_sheet:", "sheet:")
    list_file.write_text(older + older.replace("sheet:", "choice:google_sheet:"))
    plan = await _reapply(databases, tmp_path)
    assert len(plan.restored_choices) == 1  # listed both ways, switched off once
    assert await _connection_count(databases, user_id) == 0
