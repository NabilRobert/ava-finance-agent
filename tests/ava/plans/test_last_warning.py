"""The last warning before a deletion (src/ava/plans/last_warning.py, D160): owed 7 days before
the day, once, and only a warning that was delivered counts. Dates are the made-up person's in
tests/support/unpaid.py: free until 4 March 2027, warned on 31 March, deleted on 7 April."""

import uuid
from datetime import timedelta

import pytest

from ava.agreement import CURRENT_VERSION
from ava.content.account_tables import account_emails
from ava.payments.vocabulary import RequestState
from ava.plans.last_warning import write_last_warnings
from ava.plans.unpaid import unpaid_dates
from ava.plans.unpaid_decision import NOTICE
from ava.signin.email_sender import FakeEmailSender

from ...conftest import Databases
from ...support.last_warnings import LastWarnings
from ...support.payments import add_telegram
from ...support.plans import add_paid_period
from ...support.unpaid import (
    DELETED_ON,
    ENDED_ON,
    STARTS_ON,
    WARNED_ON,
    add_request,
    noon,
    set_person,
    unpaid_person,
)
from ...support.unpaid_runs import keep_start_day

A_DAY = timedelta(days=1)


@pytest.fixture
async def warnings(databases: Databases) -> LastWarnings:
    """Someone on Telegram and with an email who never paid, and was told nothing yet."""
    await keep_start_day(databases, STARTS_ON)
    user_id = await unpaid_person(databases, is_warned=False)
    await add_telegram(databases, user_id, "Contoh Orang", CURRENT_VERSION)
    await _add_email(databases, user_id)
    return LastWarnings(databases, user_id)


async def _add_email(databases: Databases, user_id: uuid.UUID) -> None:
    address = f"orang-{user_id.hex[:8]}@example.com"
    async with databases.owner.begin() as connection:
        await connection.execute(
            account_emails.insert().values(
                user_id=user_id, email=address, email_key=address, verified_at=noon(ENDED_ON)
            )
        )


# When it is owed.


async def test_it_is_owed_seven_days_before_the_deletion_and_not_sooner(
    warnings: LastWarnings,
) -> None:
    assert await warnings.write(WARNED_ON - A_DAY) == 0
    assert await warnings.write(WARNED_ON) == 1
    assert await warnings.write(WARNED_ON) == 0  # the round after, ten minutes later


async def test_someone_who_paid_once_is_warned_seven_days_before_their_own_day(
    warnings: LastWarnings,
) -> None:
    paid_until = ENDED_ON + timedelta(days=30)
    await add_paid_period(warnings.databases, warnings.user_id, ENDED_ON + A_DAY, paid_until)
    their_day = unpaid_dates(paid_until).deleted_on
    assert await warnings.write(their_day - NOTICE - A_DAY) == 0
    assert await warnings.reach_telegram(their_day - NOTICE) == their_day


async def test_it_waits_for_eight_in_the_morning(warnings: LastWarnings) -> None:
    before_eight = noon(WARNED_ON) - timedelta(hours=4, minutes=1)
    async with warnings.databases.app.begin() as connection:
        owed = await write_last_warnings(connection, before_eight, STARTS_ON, is_deletion_on=True)
    assert owed == 0


@pytest.mark.parametrize("state", [RequestState.PROOF_SENT, RequestState.APPROVED])
async def test_none_is_owed_while_a_payment_waits(
    warnings: LastWarnings, state: RequestState
) -> None:
    await add_request(warnings.databases, warnings.user_id, state)
    assert await warnings.write(WARNED_ON) == 0


async def test_none_is_owed_to_an_account_paused_at_request(warnings: LastWarnings) -> None:
    await set_person(warnings.databases, warnings.user_id, frozen_at=noon(ENDED_ON))
    assert await warnings.write(WARNED_ON) == 0


async def test_none_is_owed_to_a_test_user(warnings: LastWarnings) -> None:
    await set_person(warnings.databases, warnings.user_id, is_test_user=True)
    assert await warnings.write(WARNED_ON) == 0


async def test_none_is_owed_while_the_start_day_isnt_the_one_the_job_knows(
    warnings: LastWarnings,
) -> None:
    mistyped = STARTS_ON - timedelta(days=10)
    async with warnings.databases.app.begin() as connection:
        owed = await write_last_warnings(connection, noon(WARNED_ON), mistyped, is_deletion_on=True)
    assert owed == 0


# Only a warning that reached them counts.


async def test_a_warning_that_reached_them_is_the_only_one(warnings: LastWarnings) -> None:
    assert await warnings.reach_telegram(WARNED_ON) == DELETED_ON
    assert await warnings.reach_telegram(WARNED_ON + A_DAY) is None
    assert await warnings.days_told() == [DELETED_ON]


async def test_one_that_reached_nobody_is_owed_again_the_next_day_with_a_later_day(
    warnings: LastWarnings,
) -> None:
    await warnings.write(WARNED_ON)
    assert await warnings.days_told() == []
    assert await warnings.reach_telegram(WARNED_ON + A_DAY) == DELETED_ON + A_DAY


async def test_a_warning_after_a_payment_was_turned_down_counts(warnings: LastWarnings) -> None:
    turned_down_on = WARNED_ON - timedelta(days=5)
    await add_request(warnings.databases, warnings.user_id, RequestState.REJECTED, turned_down_on)
    assert await warnings.reach_telegram(WARNED_ON) == DELETED_ON
    assert await warnings.reach_telegram(WARNED_ON + A_DAY) is None


async def test_a_rejection_between_reading_and_sending_voids_the_warning(
    warnings: LastWarnings,
) -> None:
    await warnings.write(WARNED_ON)
    read = await warnings.read_on_telegram(WARNED_ON)
    assert read is not None
    # Decided the day before by the clock, but saved only now, after the bot read the warning.
    await add_request(
        warnings.databases, warnings.user_id, RequestState.REJECTED, WARNED_ON - A_DAY
    )
    await warnings.told_on_telegram(WARNED_ON, read)
    # So it is told again, and the new day is 7 days from then.
    assert await warnings.reach_telegram(WARNED_ON + A_DAY) == DELETED_ON + A_DAY


# While the deletion is switched off.


async def test_switched_off_the_first_warning_goes_out_but_no_second(
    warnings: LastWarnings,
) -> None:
    assert await warnings.write(WARNED_ON, is_deletion_on=False) == 1
    await warnings.reach_telegram(WARNED_ON)
    long_after = DELETED_ON + timedelta(days=20)
    assert await warnings.write(long_after, is_deletion_on=False) == 0
    assert await warnings.write(long_after, is_deletion_on=True) == 1


# The email and the bell.


async def test_an_email_resend_took_counts(warnings: LastWarnings) -> None:
    await warnings.write(WARNED_ON)
    sender = FakeEmailSender()
    await warnings.email(WARNED_ON, sender)
    assert [email.kind for email in sender.planned] == ["before_deletion"]
    assert await warnings.days_told() == [DELETED_ON]


@pytest.mark.parametrize(
    "sender", [FakeEmailSender(is_unsure=True), FakeEmailSender(is_refusing=True)]
)
async def test_an_email_that_may_not_have_gone_doesnt_count(
    warnings: LastWarnings, sender: FakeEmailSender
) -> None:
    await warnings.write(WARNED_ON)
    await warnings.email(WARNED_ON, sender)
    assert await warnings.days_told() == []


async def test_the_bell_names_the_day_they_were_told_once_for_both_channels(
    warnings: LastWarnings,
) -> None:
    await warnings.write(WARNED_ON)
    before = await warnings.days_in_the_bell()
    await warnings.reach_telegram(WARNED_ON)
    await warnings.email(WARNED_ON, FakeEmailSender())
    assert (before, await warnings.days_in_the_bell()) == ([], [DELETED_ON.isoformat()])
