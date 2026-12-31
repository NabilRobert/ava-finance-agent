"""How the unpaid deletion job runs (D160): its own daily cap, an error on one account, the
businesses left behind, and a payment approved at the same moment. Who goes and who stays is
in test_unpaid_job.py. Made-up people in a throwaway database."""

import asyncio
import uuid
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.payment_tables import payment_requests
from ava.content.tables import businesses, memberships
from ava.deletion import unpaid_job
from ava.deletion.owners import (
    GRACE_PERIOD,
    DeletionLists,
    OwnerFiles,
    delete_owner_in,
    purge_due_deletions,
    request_deletion,
)
from ava.deletion.unpaid_job import (
    MAX_UNPAID_DELETIONS_PER_DAY,
    UnpaidRun,
)
from ava.metadata.records import Owner
from ava.metadata.vocabulary import OwnerKind
from ava.payments.decisions import approve
from ava.payments.vocabulary import RequestState

from ...conftest import Databases
from ...support.ava_client import add_person
from ...support.plans import business_made
from ...support.unpaid import (
    DELETED_ON,
    STARTS_ON,
    WARNED_ON,
    add_request,
    noon,
    set_person,
    tell_day,
    unpaid_person,
)
from ...support.unpaid_runs import Runs

A_DAY = timedelta(days=1)
SEEN_WAITING_WITHIN_SECONDS = 10


@pytest.fixture
def runs(databases: Databases, tmp_path: Path) -> Runs:
    return Runs(databases, tmp_path)


# The daily cap.


async def test_unpaid_accounts_have_a_cap_of_their_own_a_day(
    databases: Databases, runs: Runs
) -> None:
    for _ in range(MAX_UNPAID_DELETIONS_PER_DAY + 1):
        await unpaid_person(databases)
    first = await runs.on(DELETED_ON)
    again = await runs.on(DELETED_ON)
    next_day = await runs.on(DELETED_ON + A_DAY)
    assert (first, again, next_day) == (UnpaidRun(2, 1), UnpaidRun(0, 1), UnpaidRun(1, 0))
    assert all("1 more unpaid accounts wait for tomorrow" in text for text in runs.heard[:2])


async def test_accounts_that_stay_use_none_of_the_cap(databases: Databases, runs: Runs) -> None:
    for _ in range(MAX_UNPAID_DELETIONS_PER_DAY):
        held = await unpaid_person(databases)
        await set_person(databases, held, frozen_at=noon(WARNED_ON))
    user_id = await unpaid_person(databases)
    assert (await runs.on(DELETED_ON)).deleted == 1
    assert not await runs.has(user_id)


async def test_unpaid_deletions_never_delay_someone_who_asked_to_leave(
    databases: Databases, runs: Runs
) -> None:
    for _ in range(MAX_UNPAID_DELETIONS_PER_DAY):
        await unpaid_person(databases)
    asked = noon(DELETED_ON) - GRACE_PERIOD * 2
    for _ in range(2):
        leaving = Owner(kind=OwnerKind.USER, owner_id=await add_person(databases.app))
        async with databases.app.begin() as connection:
            await request_deletion(connection, leaving, asked)
    unpaid = await runs.on(DELETED_ON)
    people = await purge_due_deletions(databases.owner, noon(DELETED_ON), runs.files)
    assert (unpaid.deleted, len(people.deleted), people.still_due) == (2, 2, 0)


# An error on one account.


async def test_an_account_that_cant_be_deleted_stops_neither_the_others_nor_the_alerts(
    databases: Databases,
    runs: Runs,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    broken, other, held = [await unpaid_person(databases) for _ in range(3)]
    await set_person(databases, held, frozen_at=noon(WARNED_ON))

    async def fails_on_one(
        connection: AsyncConnection, owner: Owner, now: datetime, lists: DeletionLists
    ) -> OwnerFiles:
        left = await delete_owner_in(connection, owner, now, lists)
        if owner.owner_id == broken:
            raise ValueError("kopi di warung Bu Contoh")  # an error can quote what they wrote
        return left

    monkeypatch.setattr(unpaid_job, "delete_owner_in", fails_on_one)
    first = await runs.on(DELETED_ON)
    again = await runs.on(DELETED_ON + A_DAY)
    assert (first, again) == (UnpaidRun(1, 1), UnpaidRun(0, 1))
    assert (await runs.has(broken), await runs.has(other)) == (True, False)
    assert len([text for text in runs.heard if "An error keeps" in text]) == 1
    assert len([text for text in runs.heard if "paused at their own request" in text]) == 1
    assert "error_type=ValueError" in caplog.text and "warung" not in caplog.text


async def test_an_account_that_cant_be_read_doesnt_stop_the_others(
    databases: Databases, runs: Runs
) -> None:
    unreadable, other = [await unpaid_person(databases) for _ in range(2)]
    await set_person(databases, unreadable, time_zone="Nowhere/Contoh")
    first = await runs.on(DELETED_ON)
    await runs.on(DELETED_ON + A_DAY)
    assert (first.deleted, await runs.has(unreadable), await runs.has(other)) == (1, True, False)
    assert len([text for text in runs.heard if "An error keeps" in text]) == 1


# Businesses.


async def test_the_admin_hears_which_business_has_no_members_left(
    databases: Databases, runs: Runs
) -> None:
    user_id = await unpaid_person(databases)
    alone = await business_made(databases, user_id, noon(WARNED_ON))
    shared = await business_made(databases, user_id, noon(WARNED_ON))
    colleague = await add_person(databases.app)
    async with databases.owner.begin() as connection:
        await connection.execute(
            memberships.insert().values(user_id=colleague, business_id=shared, role="member")
        )
    await runs.on(DELETED_ON)
    async with databases.owner.connect() as connection:
        left = await connection.scalar(select(func.count()).select_from(businesses))
    assert left == 2  # both stay, as after /delete
    assert alone.hex[:6] in runs.heard[0] and shared.hex[:6] not in runs.heard[0]


# A payment approved at the same moment.


async def _wait_until_the_job_waits_for_a_lock(databases: Databases) -> None:
    # This test's own database only: others run beside it on the same server.
    waiting = text(
        "SELECT count(*) FROM pg_stat_activity"
        " WHERE datname = current_database() AND wait_event_type = 'Lock'"
    )
    for _ in range(SEEN_WAITING_WITHIN_SECONDS * 20):
        async with databases.owner.connect() as connection:
            if await connection.scalar(waiting):
                return
        await asyncio.sleep(0.05)
    raise AssertionError("the job never waited for the approval")


async def _approve(connection: AsyncConnection, request_id: uuid.UUID, now: datetime) -> None:
    await approve(connection, request_id, now, STARTS_ON)


async def test_a_payment_approved_while_the_job_runs_wins(databases: Databases, runs: Runs) -> None:
    # Rejected before, so the account is due; the admin then approves it after all.
    user_id = await unpaid_person(databases, is_warned=False)
    long_ago = DELETED_ON - 20 * A_DAY
    request_id = await add_request(databases, user_id, RequestState.REJECTED, long_ago)
    await tell_day(databases, user_id, WARNED_ON, DELETED_ON)
    async with databases.app.begin() as approving:
        await _approve(approving, request_id, noon(DELETED_ON))
        job = asyncio.create_task(runs.on(DELETED_ON))  # reads "due": nothing is committed yet
        await _wait_until_the_job_waits_for_a_lock(databases)
    run = await job
    assert run.deleted == 0 and await runs.has(user_id) and runs.heard == []


async def test_someone_who_pays_while_the_job_runs_uses_none_of_the_cap(
    databases: Databases, runs: Runs
) -> None:
    # Theirs is the oldest day, so the job comes to them first.
    paying = await unpaid_person(databases, is_warned=False)
    long_ago = DELETED_ON - 20 * A_DAY
    request_id = await add_request(databases, paying, RequestState.REJECTED, long_ago)
    await tell_day(databases, paying, WARNED_ON, DELETED_ON)
    next_day = DELETED_ON + A_DAY
    for _ in range(MAX_UNPAID_DELETIONS_PER_DAY):
        other = await unpaid_person(databases, is_warned=False)
        await tell_day(databases, other, WARNED_ON, next_day)
    async with databases.app.begin() as approving:
        await _approve(approving, request_id, noon(next_day))
        job = asyncio.create_task(runs.on(next_day))
        await _wait_until_the_job_waits_for_a_lock(databases)
    run = await job
    assert (run.deleted, run.waiting) == (MAX_UNPAID_DELETIONS_PER_DAY, 0)
    assert await runs.has(paying)


async def test_a_deletion_takes_the_persons_payments_with_it(
    databases: Databases, runs: Runs
) -> None:
    user_id = await unpaid_person(databases, is_warned=False)
    await add_request(databases, user_id, RequestState.REJECTED, WARNED_ON - A_DAY)
    await tell_day(databases, user_id, WARNED_ON, DELETED_ON)
    await runs.on(DELETED_ON)
    async with databases.owner.connect() as connection:
        left = await connection.scalar(select(func.count()).select_from(payment_requests))
    assert left == 0 and not await runs.has(user_id)
