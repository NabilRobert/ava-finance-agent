"""The job that deletes accounts unpaid for 30 days (D160): who goes, who stays, the switch,
and what the admin hears. How a run goes is in test_unpaid_job_runs.py. Made-up people in a
throwaway database, with the brief's dates: warned on 31 March 2027, deleted on 7 April."""

import uuid
from dataclasses import replace
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.deletion.owners import request_deletion
from ava.deletion.unpaid_job import UnpaidRun
from ava.metadata.records import Owner
from ava.metadata.vocabulary import ApprovalStatus, OwnerKind
from ava.payments.vocabulary import RequestState
from ava.plans.plan_on import PlanToday, plan_on
from ava.plans.unpaid import unpaid_dates

from ...conftest import Databases
from ...support.plans import add_paid_period
from ...support.unpaid import (
    DELETED_ON,
    WARNED_ON,
    add_request,
    noon,
    set_person,
    tell_day,
    unpaid_person,
)
from ...support.unpaid_runs import Runs

A_DAY = timedelta(days=1)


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


async def test_nobody_is_deleted_while_plans_are_off(databases: Databases, tmp_path: Path) -> None:
    runs = Runs(databases, tmp_path, sees_the_start_first=False)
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


async def test_an_approval_holds_the_account_only_until_its_paid_days_begin(
    databases: Databases, runs: Runs
) -> None:
    """Bug 277: nobody read the page since, so the request still says "approved"."""
    user_id = await unpaid_person(databases)
    begins_on = DELETED_ON + A_DAY
    await add_request(databases, user_id, RequestState.APPROVED, WARNED_ON, starts_by=begins_on)
    while_waiting = await runs.on(DELETED_ON)
    from_that_day = await runs.on(begins_on)
    assert (while_waiting.deleted, from_that_day.deleted) == (0, 1)


@pytest.mark.parametrize("state", [RequestState.REJECTED, RequestState.UNDONE])
async def test_a_warning_from_before_a_payment_was_turned_down_deletes_nobody(
    databases: Databases, runs: Runs, state: RequestState
) -> None:
    user_id = await unpaid_person(databases)  # warned on 31 March for 7 April
    turned_down_on = DELETED_ON - A_DAY
    await add_request(databases, user_id, state, turned_down_on)
    for days_later in range(0, 15):
        assert (await runs.on(turned_down_on + days_later * A_DAY)).deleted == 0
    assert await runs.has(user_id)


async def test_someone_warned_again_after_a_proof_was_turned_down_goes_7_days_later(
    databases: Databases, runs: Runs
) -> None:
    user_id = await unpaid_person(databases)
    turned_down_on = DELETED_ON - 2 * A_DAY
    new_day = turned_down_on + 7 * A_DAY
    # The same day was named before the decision already: naming it again has to count.
    await tell_day(databases, user_id, turned_down_on - A_DAY, new_day)
    await add_request(databases, user_id, RequestState.REJECTED, turned_down_on - A_DAY)
    await tell_day(databases, user_id, turned_down_on, new_day)
    too_soon = await runs.on(new_day - A_DAY)
    in_time = await runs.on(new_day)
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
        found = await plan_on(connection, user_id, now, starts_on)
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

    with pytest.raises(TimeoutError):
        await runs.on(DELETED_ON, is_deletion_on=False, send=fail)
    await runs.on(DELETED_ON + A_DAY, is_deletion_on=False)
    assert len(runs.heard) == 1 and "AVA_UNPAID_DELETION_ON is off" in runs.heard[0]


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
