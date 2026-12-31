"""A wrong AVA_PLANS_START_ON deletes nobody (D160): the deletions job keeps the day plans start,
and once that day has passed the setting has to say the same. Made-up people, warned on 31 March
2027 and due on 7 April, in a throwaway database."""

import re
from datetime import date, timedelta
from pathlib import Path

import pytest
from sqlalchemy import text

from ava.deletion.start_day import SEEN_LATE_AT_MOST
from ava.deletion.unpaid_job import UnpaidRun
from ava.plans.plan_on import last_day_of_month_from
from ava.plans.unpaid import unpaid_dates

from ...conftest import REPO_ROOT, Databases
from ...support.unpaid import DELETED_ON, STARTS_ON, WARNED_ON, tell_day, unpaid_person
from ...support.unpaid_runs import Runs

A_DAY = timedelta(days=1)
BEFORE_THE_START = STARTS_ON - 10 * A_DAY
WRONG_YEAR = date(2026, 2, 1)
NOBODY = UnpaidRun()


@pytest.fixture
def runs(databases: Databases, tmp_path: Path) -> Runs:
    """A job that hasn't seen any start day yet."""
    return Runs(databases, tmp_path, sees_the_start_first=False)


async def test_a_day_changed_after_plans_started_deletes_nobody_and_is_told_once(
    databases: Databases, runs: Runs
) -> None:
    user_id = await unpaid_person(databases)
    await runs.on(BEFORE_THE_START)
    earlier = STARTS_ON - 5 * A_DAY
    for days_later in range(0, 3):
        run = await runs.on(DELETED_ON + days_later * A_DAY, starts_on=earlier)
        assert run == NOBODY
    assert await runs.has(user_id)
    assert len(runs.heard) == 1
    assert f"until it says {STARTS_ON} again" in runs.heard[0]


@pytest.mark.parametrize("days_from_now", [-3, 0, 30])
async def test_a_new_day_after_plans_started_never_takes_the_place_of_the_first(
    databases: Databases, runs: Runs, days_from_now: int
) -> None:
    user_id = await unpaid_person(databases, is_warned=False)
    await runs.on(STARTS_ON)
    ten_days_in = STARTS_ON + 10 * A_DAY
    await runs.on(ten_days_in, starts_on=ten_days_in + days_from_now * A_DAY)
    assert len(runs.heard) == 1 and f"until it says {STARTS_ON} again" in runs.heard[0]
    await runs.on(ten_days_in + A_DAY)  # put back the next day
    await tell_day(databases, user_id, WARNED_ON, DELETED_ON)
    assert (await runs.on(DELETED_ON)).deleted == 1


async def test_putting_the_day_back_lets_the_job_go_on_after_a_new_warning(
    databases: Databases, runs: Runs
) -> None:
    user_id = await unpaid_person(databases)
    await runs.on(BEFORE_THE_START)
    await runs.on(DELETED_ON, starts_on=WRONG_YEAR)
    put_back_on, new_day = DELETED_ON + A_DAY, DELETED_ON + 8 * A_DAY
    assert (await runs.on(put_back_on)).deleted == 0
    await tell_day(databases, user_id, put_back_on, new_day)
    assert (await runs.on(new_day)).deleted == 1


async def test_the_admin_hears_how_to_keep_a_right_day_that_differs(runs: Runs) -> None:
    a_month_early = STARTS_ON - 28 * A_DAY
    await runs.on(STARTS_ON - 5 * A_DAY, starts_on=a_month_early)
    await runs.on(STARTS_ON - 4 * A_DAY)
    assert f"If {STARTS_ON} is the right day after all" in runs.heard[0]
    assert "docs/deploy.md" in runs.heard[0]


async def test_a_day_changed_wrongly_again_is_told_again(runs: Runs) -> None:
    await runs.on(BEFORE_THE_START)
    for starts_on in (WRONG_YEAR, STARTS_ON, WRONG_YEAR):
        await runs.on(DELETED_ON, starts_on=starts_on)
    assert len(runs.heard) == 2


async def test_a_day_emptied_and_set_to_another_after_the_start_deletes_nobody(
    databases: Databases, runs: Runs
) -> None:
    user_id = await unpaid_person(databases)
    await runs.on(BEFORE_THE_START)
    await runs.on(DELETED_ON - A_DAY, starts_on=None)
    changed = await runs.on(DELETED_ON, starts_on=STARTS_ON + A_DAY)
    assert (changed, len(runs.heard)) == (NOBODY, 1)
    assert await runs.has(user_id)


async def test_a_day_emptied_after_the_start_cant_be_set_to_one_ahead(runs: Runs) -> None:
    await runs.on(STARTS_ON)
    await runs.on(STARTS_ON + A_DAY, starts_on=None)
    await runs.on(STARTS_ON + 2 * A_DAY, starts_on=STARTS_ON + 30 * A_DAY)
    assert len(runs.heard) == 1 and f"until it says {STARTS_ON} again" in runs.heard[0]


async def test_a_start_put_off_in_time_leaves_no_old_day_behind(runs: Runs) -> None:
    await runs.on(BEFORE_THE_START)
    await runs.on(BEFORE_THE_START + A_DAY, starts_on=None)
    # The first day passes while plans are off; then a new one is set.
    await runs.on(STARTS_ON + 5 * A_DAY, starts_on=STARTS_ON + 30 * A_DAY)
    assert runs.heard == []


async def test_a_day_still_ahead_may_be_moved_or_put_off(databases: Databases, runs: Runs) -> None:
    user_id = await unpaid_person(databases, is_warned=False)
    await runs.on(BEFORE_THE_START, starts_on=STARTS_ON + 20 * A_DAY)
    await runs.on(BEFORE_THE_START, starts_on=None)
    await runs.on(BEFORE_THE_START + A_DAY)
    await tell_day(databases, user_id, WARNED_ON, DELETED_ON)
    assert (await runs.on(DELETED_ON)).deleted == 1
    assert len(runs.heard) == 1  # the deletion only


async def test_a_wrong_year_typed_while_the_day_is_ahead_isnt_believed(
    databases: Databases, runs: Runs
) -> None:
    await runs.on(BEFORE_THE_START)
    await runs.on(BEFORE_THE_START, starts_on=WRONG_YEAR)
    assert len(runs.heard) == 1 and f"until it says {STARTS_ON} again" in runs.heard[0]
    # Nor does it take the place of the right day.
    await unpaid_person(databases)
    assert (await runs.on(DELETED_ON)).deleted == 1


@pytest.mark.parametrize(("days_from_now", "is_followed"), [(-20, False), (-1, False), (0, True)])
async def test_a_day_still_ahead_moves_only_to_today_or_later(
    runs: Runs, days_from_now: int, is_followed: bool
) -> None:
    await runs.on(BEFORE_THE_START)
    await runs.on(BEFORE_THE_START, starts_on=BEFORE_THE_START + days_from_now * A_DAY)
    assert (runs.heard == []) == is_followed
    if not is_followed:
        assert f"until it says {STARTS_ON} again" in runs.heard[0]


async def test_a_first_day_long_past_deletes_nobody_until_it_is_put_right(
    databases: Databases, runs: Runs
) -> None:
    user_id = await unpaid_person(databases)
    for _ in range(2):
        assert await runs.on(DELETED_ON, starts_on=WRONG_YEAR) == NOBODY
    assert await runs.has(user_id)
    assert len(runs.heard) == 1 and "If the day is wrong, correct it" in runs.heard[0]


async def test_the_command_in_the_deploy_notes_makes_a_right_day_believed(
    databases: Databases, runs: Runs
) -> None:
    await unpaid_person(databases)
    assert await runs.on(DELETED_ON) == NOBODY  # first deployed two months after the start
    assert "kept_start_day" in runs.heard[0] and "docs/deploy.md" in runs.heard[0]
    notes = (REPO_ROOT / "docs" / "deploy.md").read_text()
    commands = re.findall(r'"(INSERT INTO kept_start_day [^"]+)"', notes)
    by_hand = re.sub(r"'\d{4}-\d\d-\d\d'", f"'{STARTS_ON}'", commands[0])
    async with databases.owner.begin() as connection:
        await connection.execute(text(by_hand))
    assert (await runs.on(DELETED_ON)).deleted == 1


@pytest.mark.parametrize(("days_late", "is_believed"), [(0, True), (33, True), (34, False)])
async def test_a_first_day_is_believed_up_to_the_extra_and_the_frozen_days_late(
    runs: Runs, days_late: int, is_believed: bool
) -> None:
    await runs.on(STARTS_ON + days_late * A_DAY)
    assert (runs.heard == []) == is_believed


def test_a_day_believed_late_makes_nobody_overdue_at_once() -> None:
    for days in range(366):  # any day of the year, the shortest month too
        starts_on = STARTS_ON + days * A_DAY
        first_due = unpaid_dates(last_day_of_month_from(starts_on)).deleted_on
        assert first_due > starts_on + SEEN_LATE_AT_MOST


async def test_a_day_emptied_while_ahead_and_put_back_20_days_after_it_is_believed(
    databases: Databases, runs: Runs
) -> None:
    user_id = await unpaid_person(databases, is_warned=False)
    await runs.on(BEFORE_THE_START)
    await runs.on(BEFORE_THE_START + A_DAY, starts_on=None)
    await runs.on(STARTS_ON + 20 * A_DAY)
    assert runs.heard == []
    await tell_day(databases, user_id, WARNED_ON, DELETED_ON)
    assert (await runs.on(DELETED_ON)).deleted == 1


async def test_a_wrong_day_is_told_the_next_day_when_the_alert_failed(runs: Runs) -> None:
    def fail(_alert: str) -> None:
        raise TimeoutError("Telegram didn't answer")

    with pytest.raises(TimeoutError):
        await runs.on(DELETED_ON, starts_on=WRONG_YEAR, send=fail)
    await runs.on(DELETED_ON + A_DAY, starts_on=WRONG_YEAR)
    assert len(runs.heard) == 1
