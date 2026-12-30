"""The job that deletes accounts unpaid for 30 days (D160): who goes, who stays, its own
daily cap, the switch, and a payment approved at the same moment. Made-up people in a
throwaway database, with the brief's dates: warned on 31 March 2027, deleted on 7 April."""

import asyncio
import uuid
from collections.abc import Iterator
from dataclasses import replace
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.payment_tables import payment_requests
from ava.content.tables import businesses, memberships, users
from ava.deletion.owners import GRACE_PERIOD, purge_due_deletions, request_deletion
from ava.deletion.unpaid_job import (
    MAX_UNPAID_DELETIONS_PER_DAY,
    UnpaidJob,
    UnpaidRun,
    UnpaidSwitches,
    delete_unpaid_accounts,
)
from ava.entries.file_store import FileStore
from ava.metadata.records import Owner
from ava.metadata.vocabulary import ApprovalStatus, OwnerKind
from ava.payments.decisions import approve
from ava.payments.vocabulary import RequestState
from ava.plans.plan_on import PlanToday
from ava.plans.unpaid import unpaid_dates

from ...conftest import Databases
from ...support.ava_client import add_person
from ...support.plans import add_paid_period, business_made
from ...support.unpaid import (
    DELETED_ON,
    STARTS_ON,
    WARNED_ON,
    add_request,
    noon,
    plan_after_the_core,
    set_person,
    tell_day,
    unpaid_person,
    use_core_plans,
)

A_DAY = timedelta(days=1)
SEEN_WAITING_WITHIN_SECONDS = 10


@pytest.fixture(autouse=True)
def core_plans(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    use_core_plans(monkeypatch)
    yield


class Runs:
    """The job on this test's database, and what the admin heard."""

    def __init__(self, databases: Databases, files_dir: Path) -> None:
        self.databases = databases
        self.files = FileStore(files_dir)
        self.heard: list[str] = []

    async def on(
        self, day: date, *, is_deletion_on: bool = True, starts_on: date | None = STARTS_ON
    ) -> UnpaidRun:
        switches = UnpaidSwitches(starts_on, is_deletion_on)
        return await delete_unpaid_accounts(
            UnpaidJob(self.databases.owner, noon(day), self.files, switches, self.heard.append)
        )

    async def has(self, user_id: uuid.UUID) -> bool:
        async with self.databases.owner.connect() as connection:
            found = await connection.scalar(
                select(users.c.user_id).where(users.c.user_id == user_id)
            )
        return found is not None


@pytest.fixture
def runs(databases: Databases, tmp_path: Path) -> Runs:
    return Runs(databases, tmp_path)


# Who goes.


async def test_an_unpaid_account_is_deleted_on_its_day_and_not_before(
    databases: Databases, runs: Runs
) -> None:
    user_id = await unpaid_person(databases)
    before = await runs.on(DELETED_ON - A_DAY)
    is_there_the_day_before = await runs.has(user_id)
    on_the_day = await runs.on(DELETED_ON)
    assert (before.deleted, is_there_the_day_before) == (0, True)
    assert (on_the_day.deleted, await runs.has(user_id)) == (1, False)
    assert len(runs.heard) == 1 and user_id.hex[:6] in runs.heard[0]


# Who stays: each would be due that day but for one thing.


async def test_nobody_is_deleted_while_plans_are_off(databases: Databases, runs: Runs) -> None:
    user_id = await unpaid_person(databases)
    not_started_yet = await runs.on(DELETED_ON, starts_on=DELETED_ON + A_DAY)
    unset = await runs.on(DELETED_ON, starts_on=None)
    assert (not_started_yet, unset) == (UnpaidRun(), UnpaidRun())
    assert await runs.has(user_id) and runs.heard == []


async def test_nobody_is_deleted_while_the_switch_is_off_and_the_admin_hears_once(
    databases: Databases, runs: Runs
) -> None:
    user_id = await unpaid_person(databases)
    for day in (DELETED_ON, DELETED_ON + A_DAY, DELETED_ON + 30 * A_DAY):
        await runs.on(day, is_deletion_on=False)
    assert await runs.has(user_id)
    assert len(runs.heard) == 1 and "AVA_UNPAID_DELETION_ON is off" in runs.heard[0]


@pytest.mark.parametrize(
    "changes",
    [
        {"is_test_user": True},
        {"approval_status": ApprovalStatus.PENDING},
        {"approval_status": ApprovalStatus.DECLINED},
    ],
)
async def test_a_test_user_and_anyone_not_let_in_stay(
    databases: Databases, runs: Runs, changes: dict[str, object]
) -> None:
    user_id = await unpaid_person(databases)
    await set_person(databases, user_id, **changes)
    assert (await runs.on(DELETED_ON)).deleted == 0
    assert await runs.has(user_id) and runs.heard == []


async def test_someone_who_paid_stays(databases: Databases, runs: Runs) -> None:
    user_id = await unpaid_person(databases)
    await add_paid_period(databases, user_id, DELETED_ON - A_DAY, DELETED_ON + 28 * A_DAY)
    assert (await runs.on(DELETED_ON)).deleted == 0
    assert await runs.has(user_id)


async def test_a_waiting_proof_keeps_the_account_and_the_admin_hears_once(
    databases: Databases, runs: Runs
) -> None:
    user_id = await unpaid_person(databases)
    await add_request(databases, user_id, RequestState.PROOF_SENT)
    await runs.on(DELETED_ON - A_DAY)
    heard_before_its_day = list(runs.heard)
    for days_later in (0, 1, 60):
        await runs.on(DELETED_ON + days_later * A_DAY)
    assert await runs.has(user_id) and heard_before_its_day == []
    assert len(runs.heard) == 1 and "their payment still waits" in runs.heard[0]


async def test_a_proof_turned_down_moves_the_deletion_to_7_days_later(
    databases: Databases, runs: Runs
) -> None:
    user_id = await unpaid_person(databases)
    turned_down_on = DELETED_ON - 2 * A_DAY
    await add_request(databases, user_id, RequestState.REJECTED, turned_down_on)
    too_soon = await runs.on(turned_down_on + 6 * A_DAY)
    in_time = await runs.on(turned_down_on + 7 * A_DAY)
    assert (too_soon.deleted, in_time.deleted) == (0, 1)


async def test_someone_already_leaving_is_left_to_their_own_deletion(
    databases: Databases, runs: Runs
) -> None:
    user_id = await unpaid_person(databases)
    async with databases.app.begin() as connection:
        await request_deletion(
            connection, Owner(kind=OwnerKind.USER, owner_id=user_id), noon(DELETED_ON)
        )
    assert (await runs.on(DELETED_ON)).deleted == 0
    assert await runs.has(user_id)


async def test_an_account_paused_at_the_persons_request_stays_and_the_admin_hears_once(
    databases: Databases, runs: Runs
) -> None:
    user_id = await unpaid_person(databases)
    await set_person(databases, user_id, frozen_at=noon(WARNED_ON))
    await runs.on(DELETED_ON - A_DAY)
    heard_before_its_day = list(runs.heard)
    await runs.on(DELETED_ON)
    await runs.on(DELETED_ON + A_DAY)
    assert await runs.has(user_id) and heard_before_its_day == []
    assert len(runs.heard) == 1 and "paused at their own request" in runs.heard[0]


async def test_an_account_with_odd_dates_stays_and_the_admin_hears_once(
    databases: Databases, runs: Runs, monkeypatch: pytest.MonkeyPatch
) -> None:
    ended_too_early = date(2027, 2, 20)  # the first free month ends on 28 February

    async def plan_with_odd_dates(
        connection: AsyncConnection, user_id: uuid.UUID, now: datetime, starts_on: date | None
    ) -> PlanToday | None:
        found = await plan_after_the_core(connection, user_id, now, starts_on)
        assert found is not None
        return replace(found, ends_on=ended_too_early, unpaid=unpaid_dates(ended_too_early))

    monkeypatch.setattr("ava.plans.unpaid_facts.plan_on", plan_with_odd_dates)
    user_id = await unpaid_person(databases)
    for days_later in (0, 1):
        await runs.on(DELETED_ON + days_later * A_DAY)
    assert await runs.has(user_id)
    assert len(runs.heard) == 1 and "can't be right" in runs.heard[0]


async def test_nobody_goes_unwarned_and_the_admin_hears_once_after_7_days(
    databases: Databases, runs: Runs
) -> None:
    user_id = await unpaid_person(databases, is_warned=False)
    for days_later in range(0, 12):
        await runs.on(WARNED_ON + days_later * A_DAY)
        if days_later == 6:
            assert runs.heard == []
    assert await runs.has(user_id)
    assert len(runs.heard) == 1 and "No warning has reached" in runs.heard[0]


async def test_an_alert_that_failed_to_go_out_is_sent_the_next_day(
    databases: Databases, runs: Runs
) -> None:
    await unpaid_person(databases)

    def fail(_alert: str) -> None:
        raise TimeoutError("Telegram didn't answer")

    switches = UnpaidSwitches(STARTS_ON, is_deletion_on=False)
    with pytest.raises(TimeoutError):
        await delete_unpaid_accounts(
            UnpaidJob(databases.owner, noon(DELETED_ON), runs.files, switches, fail)
        )
    await runs.on(DELETED_ON + A_DAY, is_deletion_on=False)
    assert len(runs.heard) == 1


async def test_a_second_warning_isnt_expected_while_the_switch_is_off(
    databases: Databases, runs: Runs
) -> None:
    # Off for a month: the first warning is long past, and no new one is owed until it is on.
    await unpaid_person(databases)
    for days_later in range(0, 30):
        await runs.on(DELETED_ON + days_later * A_DAY, is_deletion_on=False)
    assert [text for text in runs.heard if "No warning" in text] == []


async def test_a_warning_that_got_through_at_last_starts_the_7_days(
    databases: Databases, runs: Runs
) -> None:
    user_id = await unpaid_person(databases, is_warned=False)
    await runs.on(WARNED_ON)
    warned_late_on = WARNED_ON + 3 * A_DAY
    await tell_day(databases, user_id, warned_late_on, warned_late_on + 7 * A_DAY)
    kept = await runs.on(DELETED_ON)
    gone = await runs.on(warned_late_on + 7 * A_DAY)
    assert (kept.deleted, gone.deleted) == (0, 1)
    assert len(runs.heard) == 1  # only the deletion: the warning did get through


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
    user_id = await unpaid_person(databases)
    long_ago = DELETED_ON - 20 * A_DAY
    request_id = await add_request(databases, user_id, RequestState.REJECTED, long_ago)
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
    paying = await unpaid_person(databases)
    long_ago = DELETED_ON - 20 * A_DAY
    request_id = await add_request(databases, paying, RequestState.REJECTED, long_ago)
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
    user_id = await unpaid_person(databases)
    await add_request(databases, user_id, RequestState.REJECTED, WARNED_ON)
    await runs.on(DELETED_ON)
    async with databases.owner.connect() as connection:
        left = await connection.scalar(select(func.count()).select_from(payment_requests))
    assert left == 0 and not await runs.has(user_id)
