"""What is read about an unpaid account before anything is decided (D160): the last payment
turned down, the days the person was told, and a pause at their own request."""

import uuid
from datetime import date, timedelta

import pytest

from ava.payments.vocabulary import RequestState
from ava.plans.unpaid_decision import DayTold, UnpaidFacts, UnpaidStep, unpaid_decision
from ava.plans.unpaid_facts import record_day_told, unpaid_facts

from ...conftest import Databases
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

REPLIED_ON = date(2027, 3, 13)
TURNED_DOWN_ON = date(2027, 4, 5)


async def _facts(databases: Databases, user_id: uuid.UUID, on: date = DELETED_ON) -> UnpaidFacts:
    async with databases.app.connect() as connection:
        return await unpaid_facts(connection, user_id, noon(on), STARTS_ON)


async def _reply_named(
    databases: Databases,
    user_id: uuid.UUID,
    replied_on: date,
    turned_down_on: date | None = None,  # the newest payment turned down it knew of
) -> None:
    async with databases.app.begin() as connection:
        known = None if turned_down_on is None else noon(turned_down_on)
        told = DayTold(noon(replied_on), DELETED_ON, False, turned_down_at=known)
        await record_day_told(connection, user_id, told)


async def test_an_unpaid_account_reads_its_days_and_nothing_else(databases: Databases) -> None:
    facts = await _facts(databases, await unpaid_person(databases, is_warned=False))
    assert facts.plan is not None and facts.plan.unpaid is not None
    assert (facts.plan.reason, facts.plan.unpaid.deleted_on) == ("unpaid", DELETED_ON)
    assert (facts.is_paused_at_request, facts.turned_down_at) == (False, None)
    assert list(facts.days_told) == []


async def test_a_day_named_again_keeps_the_first_time_and_becomes_the_last_warning(
    databases: Databases,
) -> None:
    user_id = await unpaid_person(databases, is_warned=False)
    await _reply_named(databases, user_id, REPLIED_ON)
    await tell_day(databases, user_id, WARNED_ON, DELETED_ON)
    await _reply_named(databases, user_id, WARNED_ON)
    told = (await _facts(databases, user_id)).days_told
    assert list(told) == [DayTold(noon(REPLIED_ON), DELETED_ON, is_last_warning=True)]


async def test_a_day_only_named_in_a_reply_isnt_the_last_warning(databases: Databases) -> None:
    user_id = await unpaid_person(databases, is_warned=False)
    await _reply_named(databases, user_id, REPLIED_ON)
    told = (await _facts(databases, user_id)).days_told
    assert list(told) == [DayTold(noon(REPLIED_ON), DELETED_ON, is_last_warning=False)]


@pytest.mark.parametrize(
    "state", [RequestState.REJECTED, RequestState.UNDONE, RequestState.CANCELLED]
)
async def test_a_payment_turned_down_undone_or_cancelled_after_a_proof_is_read(
    databases: Databases, state: RequestState
) -> None:
    user_id = await unpaid_person(databases)
    await add_request(databases, user_id, state, TURNED_DOWN_ON)
    assert (await _facts(databases, user_id)).turned_down_at == noon(TURNED_DOWN_ON)


async def test_a_sign_up_cancelled_before_any_proof_gives_no_more_time(
    databases: Databases,
) -> None:
    user_id = await unpaid_person(databases)
    cancelled = RequestState.CANCELLED
    await add_request(databases, user_id, cancelled, TURNED_DOWN_ON, has_proof=False)
    assert (await _facts(databases, user_id)).turned_down_at is None


async def test_the_newest_of_several_decisions_counts(databases: Databases) -> None:
    user_id = await unpaid_person(databases)
    await add_request(databases, user_id, RequestState.UNDONE, TURNED_DOWN_ON)
    await add_request(databases, user_id, RequestState.REJECTED, WARNED_ON)
    assert (await _facts(databases, user_id)).turned_down_at == noon(TURNED_DOWN_ON)


async def test_a_day_named_again_after_a_payment_was_turned_down_counts_from_then(
    databases: Databases,
) -> None:
    user_id = await unpaid_person(databases)
    await add_request(databases, user_id, RequestState.REJECTED, TURNED_DOWN_ON)
    told_again_on = TURNED_DOWN_ON + timedelta(days=1)
    await tell_day(databases, user_id, told_again_on, DELETED_ON)
    await tell_day(databases, user_id, told_again_on + timedelta(days=1), DELETED_ON)
    told = (await _facts(databases, user_id)).days_told
    known = noon(TURNED_DOWN_ON)
    assert list(told) == [DayTold(noon(told_again_on), DELETED_ON, True, turned_down_at=known)]


async def test_a_reply_after_a_payment_was_turned_down_isnt_the_last_warning(
    databases: Databases,
) -> None:
    user_id = await unpaid_person(databases)
    await add_request(databases, user_id, RequestState.UNDONE, TURNED_DOWN_ON)
    replied_on = TURNED_DOWN_ON + timedelta(days=1)
    await _reply_named(databases, user_id, replied_on, TURNED_DOWN_ON)
    told = (await _facts(databases, user_id)).days_told
    known = noon(TURNED_DOWN_ON)
    assert list(told) == [DayTold(noon(replied_on), DELETED_ON, False, turned_down_at=known)]


async def test_a_text_from_before_a_payment_was_turned_down_changes_nothing_told_since(
    databases: Databases,
) -> None:
    user_id = await unpaid_person(databases, is_warned=False)
    told_on = TURNED_DOWN_ON + timedelta(days=1)
    await _reply_named(databases, user_id, told_on, TURNED_DOWN_ON)
    before = (await _facts(databases, user_id)).days_told
    # Its last warning was written before the decision and arrives a day after the reply.
    await tell_day(databases, user_id, told_on + timedelta(days=1), DELETED_ON)
    assert (await _facts(databases, user_id)).days_told == before


async def test_a_pause_at_the_persons_request_is_read(databases: Databases) -> None:
    user_id = await unpaid_person(databases)
    await set_person(databases, user_id, frozen_at=noon(WARNED_ON))
    assert (await _facts(databases, user_id)).is_paused_at_request


async def test_a_warning_sent_while_a_payment_was_turned_down_never_counts(
    databases: Databases,
) -> None:
    user_id = await unpaid_person(databases, is_warned=False)
    written_with = (await _facts(databases, user_id, WARNED_ON)).turned_down_at
    # Saved after the warning was written, though its time is from before.
    await add_request(databases, user_id, RequestState.REJECTED, WARNED_ON - timedelta(days=1))
    warning = DayTold(noon(WARNED_ON), DELETED_ON, True, turned_down_at=written_with)
    async with databases.app.begin() as connection:
        await record_day_told(connection, user_id, warning)
    decision = unpaid_decision(await _facts(databases, user_id))
    assert decision.step == UnpaidStep.WARN
