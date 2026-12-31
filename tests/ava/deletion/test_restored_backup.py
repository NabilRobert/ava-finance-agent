"""A backup from before someone paid is restored (bug 293): the payment is gone from it, their
warning is not. Nobody goes on the old warning: they are warned again, and go at least 7 days
later. Made-up people, warned on 31 March 2027 for 7 April, in a throwaway database."""

import logging
import uuid
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import delete, select, text, update

from ava.content.payment_tables import payment_requests
from ava.content.plan_tables import paid_periods
from ava.content.tables import users
from ava.content.unpaid_tables import everyones_wait
from ava.deletion.owner_jobs import run_reapply
from ava.payments.decisions import approve
from ava.people.freezing import freeze_person
from ava.plans.everyones_wait import (
    everyones_wait_started_over_at,
    note_restarts,
    start_everyones_wait_over,
)
from ava.settings import AvaSettings

from ...conftest import Databases
from ...support.ava_client import CALLER_KEY, MASTER_KEY
from ...support.payments import Payer, add_payer, with_a_proof
from ...support.unpaid import DELETED_ON, JOINED, STARTS_ON, WARNED_ON, noon, tell_day
from ...support.unpaid_runs import Runs, goes_7_days_after_one_new_warning

PAID_ON = DELETED_ON - timedelta(days=1)
ANOTHER_DATABASE = "1:1"  # as a row from a backup has it: no real server or table has these ids

type Step = Callable[[Databases, Payer], Awaitable[None]]


@pytest.fixture
def runs(databases: Databases, tmp_path: Path) -> Runs:
    return Runs(databases, tmp_path)


async def _sends_a_proof(databases: Databases, payer: Payer) -> None:
    await with_a_proof(databases, payer, noon(PAID_ON))


async def _is_approved(databases: Databases, payer: Payer) -> None:
    request = await with_a_proof(databases, payer, noon(PAID_ON))
    async with databases.app.begin() as connection:
        await approve(connection, request.request_id, noon(PAID_ON), STARTS_ON)


async def _is_paused(databases: Databases, payer: Payer) -> None:
    async with databases.app.begin() as connection:
        assert await freeze_person(connection, payer.user_id, "asked", noon(PAID_ON))


AFTER_THE_BACKUP = pytest.mark.parametrize(
    "after_the_backup",
    [
        pytest.param(_is_approved, id="payment approved"),
        pytest.param(_sends_a_proof, id="proof waits"),
        pytest.param(_is_paused, id="paused"),
    ],
)


async def _restore(databases: Databases, user_id: uuid.UUID) -> None:
    """The night before PAID_ON again: what came after it was never there, so no trigger may see
    it go."""
    theirs = users.c.user_id == user_id
    async with databases.owner.begin() as connection:
        await connection.execute(delete(paid_periods).where(paid_periods.c.user_id == user_id))
        await connection.execute(
            delete(payment_requests).where(payment_requests.c.user_id == user_id)
        )
        await connection.execute(text("ALTER TABLE users DISABLE TRIGGER users_unpaid_hold_lifted"))
        await connection.execute(
            update(users).where(theirs).values(frozen_at=None, frozen_reason=None)
        )
        await connection.execute(text("ALTER TABLE users ENABLE TRIGGER users_unpaid_hold_lifted"))


async def _warned_then_restored(databases: Databases, runs: Runs, after_the_backup: Step) -> Payer:
    payer = await add_payer(databases, joined=JOINED)
    await tell_day(databases, payer.user_id, WARNED_ON, DELETED_ON)
    await runs.on(PAID_ON - timedelta(days=1))
    await after_the_backup(databases, payer)
    await _restore(databases, payer.user_id)
    return payer


async def _start_over(databases: Databases, now: datetime) -> None:
    async with databases.owner.begin() as connection:
        await start_everyones_wait_over(connection, now)


async def _started_over_at(databases: Databases) -> datetime | None:
    async with databases.app.connect() as connection:
        return await everyones_wait_started_over_at(connection)


def _settings(databases: Databases, tmp_path: Path) -> AvaSettings:
    """With no deletion list: nobody on it came back."""
    return AvaSettings(
        caller_key=CALLER_KEY,
        master_key=MASTER_KEY,
        owner_database_url=databases.owner.url.render_as_string(hide_password=False),
        files_dir=tmp_path / "files",
        deletion_list=tmp_path / "deleted-owners.txt",
    )


# With `ava deletions-reapply --yes`, as docs/backups.md says.


@AFTER_THE_BACKUP
async def test_after_the_reapply_the_old_warning_deletes_nobody(
    databases: Databases, runs: Runs, tmp_path: Path, after_the_backup: Step
) -> None:
    await _warned_then_restored(databases, runs, after_the_backup)
    _, deleted_again = await run_reapply(_settings(databases, tmp_path), is_confirmed=True)
    assert deleted_again == 0
    assert (await runs.on(DELETED_ON)).deleted == 0


@AFTER_THE_BACKUP
async def test_someone_who_still_doesnt_pay_goes_7_days_after_a_new_warning(
    databases: Databases, runs: Runs, after_the_backup: Step
) -> None:
    payer = await _warned_then_restored(databases, runs, after_the_backup)
    await _start_over(databases, noon(PAID_ON))
    assert (await runs.on(DELETED_ON)).deleted == 0
    await goes_7_days_after_one_new_warning(runs, payer.user_id, DELETED_ON)


async def test_a_look_without_yes_leaves_the_old_warning_standing(
    databases: Databases, runs: Runs, tmp_path: Path
) -> None:
    payer = await add_payer(databases, joined=JOINED)
    await tell_day(databases, payer.user_id, WARNED_ON, DELETED_ON)
    await run_reapply(_settings(databases, tmp_path), is_confirmed=False)
    assert await _started_over_at(databases) is None
    assert (await runs.on(DELETED_ON)).deleted == 1


async def test_it_starts_over_while_plans_are_off_and_they_stay_noted_as_off(
    databases: Databases,
) -> None:
    async with databases.owner.begin() as connection:
        await note_restarts(connection, None, noon(PAID_ON))
    await _start_over(databases, noon(DELETED_ON))
    async with databases.app.connect() as connection:
        row = (await connection.execute(select(everyones_wait))).one()
    assert (row.are_plans_off, row.started_over_at) == (True, noon(DELETED_ON))


async def test_a_backup_from_before_the_table_has_nothing_to_start_over(
    databases: Databases,
) -> None:
    async with databases.owner.begin() as connection:
        await connection.execute(text("DROP TABLE everyones_wait"))
    await _start_over(databases, noon(PAID_ON))  # no error


# When the job runs before anybody typed the command.


async def _comes_from_a_backup(databases: Databases) -> None:
    async with databases.owner.begin() as connection:
        await connection.execute(update(everyones_wait).values(written_in=ANOTHER_DATABASE))


@AFTER_THE_BACKUP
async def test_the_job_notices_a_restore_itself_once(
    databases: Databases, runs: Runs, after_the_backup: Step, caplog: pytest.LogCaptureFixture
) -> None:
    payer = await _warned_then_restored(databases, runs, after_the_backup)
    await _comes_from_a_backup(databases)
    with caplog.at_level(logging.WARNING, logger="ava.plans.everyones_wait"):
        assert (await runs.on(DELETED_ON)).deleted == 0
        await goes_7_days_after_one_new_warning(runs, payer.user_id, DELETED_ON)
    assert caplog.messages == [
        "a backup was restored: everyone's wait before a deletion starts over"
    ]


async def test_a_table_made_anew_is_seen_as_another_database(databases: Databases) -> None:
    """What pg_restore does: the row is the same, in a table that was created again."""
    async with databases.owner.begin() as connection:
        await note_restarts(connection, STARTS_ON, noon(WARNED_ON))
        for statement in (
            "ALTER TABLE everyones_wait RENAME TO from_the_dump",
            "CREATE TABLE everyones_wait (LIKE from_the_dump INCLUDING ALL)",
            "INSERT INTO everyones_wait SELECT * FROM from_the_dump",
        ):
            await connection.execute(text(statement))
        await note_restarts(connection, STARTS_ON, noon(PAID_ON))
        assert await everyones_wait_started_over_at(connection) == noon(PAID_ON)


async def test_yosan_starting_again_in_the_same_database_starts_nothing_over(
    databases: Databases,
) -> None:
    for day in (WARNED_ON, PAID_ON):
        async with databases.app.begin() as connection:
            await note_restarts(connection, STARTS_ON, noon(day))
    assert await _started_over_at(databases) is None
