"""Something kept an unpaid account past its day and then ended (bug 283): the old warning no
longer counts, so nobody goes the first night after. They are warned again, and go at least 7
days later. Made-up people, warned on 31 March 2027 for 7 April, in a throwaway database."""

import base64
import uuid
from collections.abc import Awaitable, Callable
from datetime import timedelta
from pathlib import Path

import pytest
from sqlalchemy import select

from ava.agreement import CURRENT_VERSION
from ava.content.tables import users
from ava.content.unpaid_tables import unpaid_holds_ended
from ava.deletion.owners import cancel_deletion, request_deletion
from ava.metadata.records import Owner
from ava.metadata.vocabulary import OwnerKind
from ava.people.freezing import freeze_person, unfreeze_person
from ava.plans.free_month_again import AccountOutcome, give_free_month_again
from ava.plans.named_days import named_days_of
from ava.plans.reminder_loop import note_switch_now

from ...conftest import Databases
from ...support.ava_client import MASTER_KEY
from ...support.last_warnings import LastWarnings
from ...support.payments import add_payer, add_telegram, paying_ava, post_sign_up, send_proof
from ...support.unpaid import (
    DELETED_ON,
    JOINED,
    STARTS_ON,
    WARNED_ON,
    noon,
    set_person,
    tell_day,
    unpaid_person,
)
from ...support.unpaid_runs import Runs
from ...support.whatsapp_people import add_email

A_DAY = timedelta(days=1)
HELD_FROM = DELETED_ON - A_DAY
ENDED_ON = DELETED_ON + 3 * A_DAY
NEW_DAY = ENDED_ON + 7 * A_DAY
EMAIL = "contoh291@example.com"

type Step = Callable[[Databases, uuid.UUID], Awaitable[None]]


@pytest.fixture
def runs(databases: Databases, tmp_path: Path) -> Runs:
    return Runs(databases, tmp_path)


def _leaving(user_id: uuid.UUID) -> Owner:
    return Owner(kind=OwnerKind.USER, owner_id=user_id)


async def _asks_to_leave(databases: Databases, user_id: uuid.UUID) -> None:
    async with databases.app.begin() as connection:
        await request_deletion(connection, _leaving(user_id), noon(HELD_FROM))


async def _changes_their_mind(databases: Databases, user_id: uuid.UUID) -> None:
    async with databases.app.begin() as connection:
        assert await cancel_deletion(connection, _leaving(user_id))


async def _is_paused(databases: Databases, user_id: uuid.UUID) -> None:
    async with databases.app.begin() as connection:
        assert await freeze_person(connection, user_id, "asked", noon(HELD_FROM))


async def _is_unpaused(databases: Databases, user_id: uuid.UUID) -> None:
    async with databases.app.begin() as connection:
        assert await unfreeze_person(connection, user_id, noon(ENDED_ON))


async def _becomes_a_test_user(databases: Databases, user_id: uuid.UUID) -> None:
    await set_person(databases, user_id, is_test_user=True)


async def _is_no_test_user_any_more(databases: Databases, user_id: uuid.UUID) -> None:
    await set_person(databases, user_id, is_test_user=False)


async def _goes_7_days_after_one_new_warning(
    databases: Databases, runs: Runs, user_id: uuid.UUID
) -> None:
    warnings = LastWarnings(databases, user_id)
    assert await warnings.write(ENDED_ON) == 1
    await tell_day(databases, user_id, ENDED_ON, NEW_DAY)
    assert await warnings.write(ENDED_ON + A_DAY) == 0
    too_soon, in_time = await runs.on(NEW_DAY - A_DAY), await runs.on(NEW_DAY)
    assert (too_soon.deleted, in_time.deleted) == (0, 1)


HOLDS = pytest.mark.parametrize(
    ("begins", "ends"),
    [
        pytest.param(_asks_to_leave, _changes_their_mind, id="undid their deletion"),
        pytest.param(_is_paused, _is_unpaused, id="unpaused"),
        pytest.param(_becomes_a_test_user, _is_no_test_user_any_more, id="was a test user"),
    ],
)


@HOLDS
async def test_after_a_hold_the_old_warning_deletes_nobody(
    databases: Databases, runs: Runs, begins: Step, ends: Step
) -> None:
    user_id = await unpaid_person(databases)
    await begins(databases, user_id)
    assert (await runs.on(DELETED_ON)).deleted == 0
    await ends(databases, user_id)
    for days_later in range(0, 10):
        assert (await runs.on(ENDED_ON + days_later * A_DAY)).deleted == 0


@HOLDS
async def test_a_hold_that_came_and_went_between_two_runs_counts_too(
    databases: Databases, runs: Runs, begins: Step, ends: Step
) -> None:
    user_id = await unpaid_person(databases)
    await runs.on(HELD_FROM)
    await begins(databases, user_id)
    await ends(databases, user_id)
    assert (await runs.on(DELETED_ON)).deleted == 0


@HOLDS
async def test_after_a_hold_they_are_warned_again_and_go_7_days_later(
    databases: Databases, runs: Runs, begins: Step, ends: Step
) -> None:
    user_id = await unpaid_person(databases)
    await begins(databases, user_id)
    await runs.on(DELETED_ON)
    await ends(databases, user_id)
    await _goes_7_days_after_one_new_warning(databases, runs, user_id)


@HOLDS
async def test_a_warning_written_before_the_hold_ended_doesnt_count_after_it(
    databases: Databases, runs: Runs, begins: Step, ends: Step
) -> None:
    """Its words were read, then the hold came and went, and only then did it arrive."""
    user_id = await unpaid_person(databases, is_warned=False)
    await add_telegram(databases, user_id, "Contoh Orang", CURRENT_VERSION)
    await runs.on(HELD_FROM - A_DAY)  # the job knows the start day, or no warning is written
    warnings = LastWarnings(databases, user_id)
    await warnings.write(HELD_FROM)
    on_its_way = await warnings.read_on_telegram(HELD_FROM)
    await begins(databases, user_id)
    await ends(databases, user_id)
    assert on_its_way is not None
    await warnings.told_on_telegram(HELD_FROM, on_its_way)
    for days_later in range(0, 10):
        assert (await runs.on(HELD_FROM + days_later * A_DAY)).deleted == 0


async def test_after_undoing_their_deletion_they_can_pay_at_once(databases: Databases) -> None:
    payer = await add_payer(databases)  # frozen for not paying since November 2026
    await _asks_to_leave(databases, payer.user_id)
    async with paying_ava(databases) as client:
        while_leaving = await post_sign_up(client, payer)
        await _changes_their_mind(databases, payer.user_id)
        after_undo = await post_sign_up(client, payer)
        proof = await send_proof(client, payer)
    assert while_leaving.is_error
    assert (after_undo.is_success, proof.is_success) == (True, True)


async def test_after_a_hold_a_text_names_a_day_7_days_away_not_the_past_one(
    databases: Databases,
) -> None:
    user_id = await unpaid_person(databases)
    await _is_paused(databases, user_id)
    await _is_unpaused(databases, user_id)
    async with databases.app.connect() as connection:
        days = await named_days_of(connection, user_id, noon(ENDED_ON), STARTS_ON)
    assert days is not None and days.deleted_on == NEW_DAY


async def test_a_deletion_that_is_carried_out_keeps_nothing_of_the_hold(
    databases: Databases,
) -> None:
    """The person's row may be gone before the request's: the trigger must not stop that."""
    user_id = await unpaid_person(databases)
    await _asks_to_leave(databases, user_id)
    async with databases.owner.begin() as connection:
        await connection.execute(users.delete().where(users.c.user_id == user_id))
        await cancel_deletion(connection, _leaving(user_id))
        kept = await connection.scalar(
            select(unpaid_holds_ended.c.ended_at).where(unpaid_holds_ended.c.user_id == user_id)
        )
    assert kept is None


async def _is_given_the_month(databases: Databases, user_id: uuid.UUID) -> AccountOutcome:
    """The admin types their email on the free-month card; what it did to the account."""
    await add_email(databases.app, user_id, EMAIL)
    async with databases.app.begin() as connection:
        given = await give_free_month_again(
            connection, base64.b64decode(MASTER_KEY), EMAIL, noon(HELD_FROM), STARTS_ON
        )
    return given.account.outcome


async def test_a_free_month_given_back_voids_the_old_warning(
    databases: Databases, runs: Runs
) -> None:
    """Their month was cut and is a full one again (D161), but it is over too, and their
    warning came so late that its day is still ahead."""
    user_id = await unpaid_person(databases, is_warned=False)
    await set_person(databases, user_id, free_month_ends_on=JOINED.date() - A_DAY)
    await tell_day(databases, user_id, WARNED_ON, DELETED_ON)
    await runs.on(HELD_FROM)
    assert await _is_given_the_month(databases, user_id) == AccountOutcome.CHANGED
    assert (await runs.on(DELETED_ON)).deleted == 0
    assert (await runs.on(ENDED_ON)).deleted == 0
    await _goes_7_days_after_one_new_warning(databases, runs, user_id)


async def test_a_free_month_that_was_never_cut_leaves_the_warning_standing(
    databases: Databases, runs: Runs
) -> None:
    """The gift only marks them (D161): what they owe and what they were told are the same."""
    user_id = await unpaid_person(databases)
    await runs.on(HELD_FROM)
    assert await _is_given_the_month(databases, user_id) == AccountOutcome.UNCHANGED
    assert (await runs.on(DELETED_ON)).deleted == 1


# Plans off and on again.


async def test_after_plans_were_off_the_old_warning_deletes_nobody(
    databases: Databases, runs: Runs
) -> None:
    user_id = await unpaid_person(databases)
    await runs.on(DELETED_ON, starts_on=None)
    assert (await runs.on(ENDED_ON)).deleted == 0
    await _goes_7_days_after_one_new_warning(databases, runs, user_id)


async def test_plans_off_between_two_runs_are_noted_as_yosan_starts(
    databases: Databases, runs: Runs
) -> None:
    await unpaid_person(databases)
    await runs.on(HELD_FROM)
    await note_switch_now(databases.app, None, noon(HELD_FROM))
    await note_switch_now(databases.app, STARTS_ON, noon(HELD_FROM))
    assert (await runs.on(DELETED_ON)).deleted == 0


async def test_restarting_yosan_with_plans_on_voids_no_warning(
    databases: Databases, runs: Runs
) -> None:
    await unpaid_person(databases)
    await runs.on(HELD_FROM)
    await note_switch_now(databases.app, STARTS_ON, noon(HELD_FROM))
    assert (await runs.on(DELETED_ON)).deleted == 1
