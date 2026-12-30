"""`ava deletions-reapply --yes` gives each deletion that waits its 3 days again (bug 295): an
Undo made after the backup is gone from it, and the request it undid is back. Made-up people in
a throwaway database, with the times a real run has: it reads the clock itself."""

import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import select, update

from ava.content.asset_tables import holding_deletions, holdings
from ava.deletion.owner_jobs import ReapplyRun, run_reapply
from ava.deletion.owners import (
    BLOCK_GRACE,
    pending_deadline,
    purge_due_deletions,
    request_deletion,
)
from ava.entries.file_store import FileStore
from ava.holdings import deletion as holdings_deletion
from ava.metadata.records import Owner
from ava.metadata.vocabulary import OwnerKind

from ...conftest import Databases
from ...support.ava_client import add_person
from ...support.holding_fixtures import add_gold, owner_settings

A_DAY = timedelta(days=1)
JUST_UNDER_3_DAYS = timedelta(days=2, hours=23)
JUST_OVER_3_DAYS = timedelta(days=3, hours=1)
ASKED_BEFORE = pytest.mark.parametrize(
    "asked_before",
    [pytest.param(2 * A_DAY, id="due tomorrow"), pytest.param(5 * A_DAY, id="due already")],
)


async def _asked_to_leave(
    databases: Databases, asked_before: timedelta, grace: timedelta = 3 * A_DAY
) -> Owner:
    owner = Owner(kind=OwnerKind.USER, owner_id=await add_person(databases.app))
    async with databases.app.begin() as connection:
        await request_deletion(connection, owner, datetime.now(UTC) - asked_before, grace)
    return owner


async def _asked_for_holdings(databases: Databases, asked_before: timedelta) -> uuid.UUID:
    """With one holding, and reminded of the day already."""
    user_id = await add_person(databases.app)
    asked_at = datetime.now(UTC) - asked_before
    async with databases.owner.begin() as connection:
        old = await add_gold(connection, user_id, 10_000)
        await connection.execute(
            update(holdings).where(holdings.c.holding_id == old).values(created_at=asked_at)
        )
        await holdings_deletion.request_deletion(connection, user_id, asked_at)
        await holdings_deletion.mark_reminded(connection, user_id, asked_at)
    return user_id


async def _reapply(
    databases: Databases, tmp_path: Path, *listed: str, is_confirmed: bool = True
) -> ReapplyRun:
    settings = owner_settings(databases.owner, tmp_path)
    settings.deletion_list.write_text("\n".join(listed))
    return await run_reapply(settings, is_confirmed=is_confirmed)


async def _people_gone_after(databases: Databases, tmp_path: Path, wait: timedelta) -> int:
    night = datetime.now(UTC) + wait
    return len((await purge_due_deletions(databases.owner, night, FileStore(tmp_path))).deleted)


async def _holdings_gone_after(databases: Databases, wait: timedelta) -> int:
    night = datetime.now(UTC) + wait
    return len(await holdings_deletion.purge_due_holdings(databases.owner, night))


@ASKED_BEFORE
async def test_a_request_that_is_back_is_carried_out_no_sooner_than_3_days_later(
    databases: Databases, tmp_path: Path, asked_before: timedelta
) -> None:
    await _asked_to_leave(databases, asked_before)
    assert (await _reapply(databases, tmp_path)).postponed == 1
    assert await _people_gone_after(databases, tmp_path, JUST_UNDER_3_DAYS) == 0
    assert await _people_gone_after(databases, tmp_path, JUST_OVER_3_DAYS) == 1


async def test_a_later_day_is_not_brought_forward(databases: Databases, tmp_path: Path) -> None:
    """A Block's, a week after it (D91)."""
    owner = await _asked_to_leave(databases, timedelta(0), BLOCK_GRACE)
    async with databases.app.connect() as connection:
        before = await pending_deadline(connection, owner)
    assert (await _reapply(databases, tmp_path)).postponed == 0
    async with databases.app.connect() as connection:
        assert await pending_deadline(connection, owner) == before


@ASKED_BEFORE
async def test_a_holdings_deletion_waits_3_days_again_with_a_new_reminder(
    databases: Databases, tmp_path: Path, asked_before: timedelta
) -> None:
    user_id = await _asked_for_holdings(databases, asked_before)
    assert (await _reapply(databases, tmp_path)).postponed == 1
    async with databases.app.connect() as connection:
        in_two_days = datetime.now(UTC) + 2 * A_DAY + timedelta(hours=1)
        owed = await holdings_deletion.owed_deletion_reminder(connection, user_id, in_two_days)
    assert owed is not None
    assert await _holdings_gone_after(databases, JUST_UNDER_3_DAYS) == 0
    assert await _holdings_gone_after(databases, JUST_OVER_3_DAYS) == 1


async def test_a_later_holdings_deletion_is_not_brought_forward(
    databases: Databases, tmp_path: Path
) -> None:
    user_id = await _asked_for_holdings(databases, -A_DAY)  # so it is due in 4 days
    async with databases.app.connect() as connection:
        before = await holdings_deletion.pending_until(connection, user_id)
    assert (await _reapply(databases, tmp_path)).postponed == 0
    async with databases.app.connect() as connection:
        assert await holdings_deletion.pending_until(connection, user_id) == before


async def test_holdings_already_deleted_wait_for_no_second_deletion(
    databases: Databases, tmp_path: Path
) -> None:
    """The list says the request was carried out after the backup. Left waiting, it would take
    what they added since as well."""
    user_id = await _asked_for_holdings(databases, 5 * A_DAY)
    deleted_at = datetime.now(UTC) - A_DAY
    run = await _reapply(databases, tmp_path, f"holdings:{user_id}:{deleted_at.isoformat()}")
    assert (run.deleted, run.postponed) == (1, 0)
    assert await _holdings_gone_after(databases, JUST_OVER_3_DAYS) == 0
    async with databases.owner.connect() as connection:
        kept = await connection.scalar(select(holding_deletions.c.deleted_at))
    assert kept == deleted_at


async def test_someone_on_the_list_is_deleted_at_once_and_not_counted_as_moved(
    databases: Databases, tmp_path: Path
) -> None:
    owner = await _asked_to_leave(databases, 2 * A_DAY)
    run = await _reapply(databases, tmp_path, f"user:{owner.owner_id}")
    assert (run.deleted, run.postponed) == (1, 0)


async def test_a_look_without_yes_moves_nothing(databases: Databases, tmp_path: Path) -> None:
    await _asked_to_leave(databases, 2 * A_DAY)
    assert (await _reapply(databases, tmp_path, is_confirmed=False)).postponed == 0
    assert await _people_gone_after(databases, tmp_path, A_DAY + timedelta(hours=1)) == 1
