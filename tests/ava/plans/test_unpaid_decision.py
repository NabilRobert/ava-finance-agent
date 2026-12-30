"""Who may be deleted for not paying, and when (D160): every row of the deletion's case
table, and every side where nobody is deleted. The brief's example: free until 4 March 2027,
frozen from 8 March, deleted on 7 April. No database: the decision is one pure function."""

from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from itertools import product
from zoneinfo import ZoneInfo

import pytest

from ava.plans.catalog import PlanName
from ava.plans.plan_on import PlanReason, PlanToday
from ava.plans.unpaid import unpaid_dates
from ava.plans.unpaid_decision import (
    DayTold,
    UnpaidDecision,
    UnpaidFacts,
    UnpaidReason,
    UnpaidStep,
    unpaid_decision,
)

PLANS_START_ON = date(2027, 2, 1)
FREE_UNTIL = date(2027, 3, 4)
FROZEN_FROM = date(2027, 3, 8)
WARNED_ON = date(2027, 3, 31)  # 7 days before the deletion
DELETED_ON = date(2027, 4, 7)
A_DAY = timedelta(days=1)


def _noon(day: date) -> datetime:
    """Midday in Jakarta."""
    return datetime(day.year, day.month, day.day, 5, tzinfo=UTC)


def _told(
    told_on: date,
    named_day: date,
    *,
    turned_down_at: datetime | None = None,
    is_last_warning: bool = True,
) -> DayTold:
    """`turned_down_at`: the newest payment turned down when the text was written."""
    return DayTold(_noon(told_on), named_day, is_last_warning, turned_down_at)


LAST_WARNING = _told(WARNED_ON, DELETED_ON)


def _plan(today: date, reason: PlanReason = "unpaid") -> PlanToday:
    zone = ZoneInfo("Asia/Jakarta")
    unpaid = unpaid_dates(FREE_UNTIL)
    return PlanToday(PlanName.PRIBADI, reason, FREE_UNTIL, today, zone, unpaid)


def _facts(
    today: date, *told: DayTold, turned_down_at: datetime | None = None, is_paused: bool = False
) -> UnpaidFacts:
    return UnpaidFacts(_plan(today), PLANS_START_ON, is_paused, turned_down_at, told)


def _neither(reason: UnpaidReason, deletes_on: date | None) -> UnpaidDecision:
    return UnpaidDecision(UnpaidStep.NEITHER, reason, deletes_on)


def _warn(reason: UnpaidReason, deletes_on: date) -> UnpaidDecision:
    return UnpaidDecision(UnpaidStep.WARN, reason, deletes_on)


def _held(reason: UnpaidReason, held_from: date = DELETED_ON) -> UnpaidDecision:
    return UnpaidDecision(UnpaidStep.NEITHER, reason, None, held_from)


DELETE = UnpaidDecision(UnpaidStep.DELETE, UnpaidReason.TOLD_AND_DUE, DELETED_ON)


# The usual way: frozen, warned 7 days before, deleted on the 30th day.


@pytest.mark.parametrize("today", [FROZEN_FROM, WARNED_ON - A_DAY])
def test_a_frozen_account_is_left_alone_until_7_days_before_its_day(today: date) -> None:
    assert unpaid_decision(_facts(today)) == _neither(UnpaidReason.TOO_EARLY, DELETED_ON)


def test_the_last_warning_is_due_7_days_before_the_deletion() -> None:
    expected = _warn(UnpaidReason.LAST_WARNING_DUE, DELETED_ON)
    assert unpaid_decision(_facts(WARNED_ON)) == expected


@pytest.mark.parametrize("today", [WARNED_ON, DELETED_ON - A_DAY])
def test_a_warned_account_waits_for_its_day_and_isnt_warned_twice(today: date) -> None:
    expected = _neither(UnpaidReason.TOLD_AND_WAITING, DELETED_ON)
    assert unpaid_decision(_facts(today, LAST_WARNING)) == expected


def test_a_warned_account_may_be_deleted_on_its_day() -> None:
    assert unpaid_decision(_facts(DELETED_ON, LAST_WARNING)) == DELETE


# Nobody is deleted: each of these on a day the account would otherwise go.


def test_nobody_is_deleted_while_plans_are_off() -> None:
    facts = replace(_facts(DELETED_ON, LAST_WARNING), plan=None)
    assert unpaid_decision(facts) == _neither(UnpaidReason.PLANS_OFF, None)


def test_a_test_user_is_never_deleted() -> None:
    marked = replace(_plan(DELETED_ON), is_test_user=True)
    for plan in (marked, _plan(DELETED_ON, "test_user")):
        facts = replace(_facts(DELETED_ON, LAST_WARNING), plan=plan)
        assert unpaid_decision(facts) == _neither(UnpaidReason.TEST_USER, None)


@pytest.mark.parametrize("reason", ["paid", "free_month", "grace"])
def test_someone_who_paid_in_the_meantime_is_never_deleted(reason: PlanReason) -> None:
    facts = replace(_facts(DELETED_ON, LAST_WARNING), plan=_plan(DELETED_ON, reason))
    assert unpaid_decision(facts) == _neither(UnpaidReason.PAID_UP, None)


def test_a_proof_waiting_for_the_admin_stops_the_deletion() -> None:
    waiting = replace(_plan(DELETED_ON), is_proof_waiting=True)
    facts = replace(_facts(DELETED_ON, LAST_WARNING), plan=waiting)
    assert unpaid_decision(facts) == _held(UnpaidReason.PROOF_WAITING)


def test_an_account_paused_at_the_persons_request_is_never_deleted() -> None:
    facts = _facts(DELETED_ON, LAST_WARNING, is_paused=True)
    assert unpaid_decision(facts) == _held(UnpaidReason.PAUSED_AT_REQUEST)


def test_an_account_paused_at_the_persons_request_gets_no_last_warning() -> None:
    decision = unpaid_decision(_facts(WARNED_ON, is_paused=True))
    assert decision.step == UnpaidStep.NEITHER


def test_a_plan_that_ended_before_the_first_free_month_did_is_left_to_the_admin() -> None:
    # With plans from 1 February, the first free month ends on 28 February.
    plan = _plan(date(2027, 5, 1))
    in_order, too_early = date(2027, 2, 28), date(2027, 2, 27)
    decisions = [
        unpaid_decision(
            replace(
                _facts(date(2027, 5, 1), LAST_WARNING),
                plan=replace(plan, ends_on=ended, unpaid=unpaid_dates(ended)),
            )
        )
        for ended in (in_order, too_early)
    ]
    assert decisions[0].step == UnpaidStep.WARN  # long past the day it was told
    assert decisions[1] == _held(UnpaidReason.ODD_DATES)


@pytest.mark.parametrize(
    ("ended_on", "is_odd"), [(date(2027, 1, 30), True), (date(2027, 1, 31), False)]
)
def test_a_free_month_used_before_may_end_the_day_before_plans_start(
    ended_on: date, is_odd: bool
) -> None:
    plan = replace(
        _plan(DELETED_ON), ends_on=ended_on, unpaid=unpaid_dates(ended_on), is_free_month_used=True
    )
    decision = unpaid_decision(replace(_facts(DELETED_ON), plan=plan))
    assert (decision.reason == UnpaidReason.ODD_DATES) == is_odd
    assert (decision.step == UnpaidStep.WARN) != is_odd


@pytest.mark.parametrize("days_late", [0, 1, 60])
def test_nobody_is_deleted_without_a_warning_however_late(days_late: int) -> None:
    today = DELETED_ON + timedelta(days=days_late)
    expected = _warn(UnpaidReason.LAST_WARNING_DUE, today + timedelta(days=7))
    assert unpaid_decision(_facts(today)) == expected


def test_a_warning_from_an_earlier_freeze_doesnt_count() -> None:
    before_this_freeze = _told(FROZEN_FROM - A_DAY, DELETED_ON)
    decision = unpaid_decision(_facts(DELETED_ON, before_this_freeze))
    assert decision.step == UnpaidStep.WARN


# The warning went out late, or named another day.


def test_a_late_warning_moves_the_deletion_to_7_days_after_it() -> None:
    sent_late = _told(date(2027, 4, 3), date(2027, 4, 10))
    waiting = unpaid_decision(_facts(date(2027, 4, 9), sent_late))
    due = unpaid_decision(_facts(date(2027, 4, 10), sent_late))
    assert waiting == _neither(UnpaidReason.TOLD_AND_WAITING, date(2027, 4, 10))
    assert due.step == UnpaidStep.DELETE


def test_a_warning_sent_less_than_7_days_ago_never_allows_a_deletion() -> None:
    # Named too near a day: it can't come from this function, so nobody may go on it.
    too_near = _told(DELETED_ON - timedelta(days=6), DELETED_ON)
    assert unpaid_decision(_facts(DELETED_ON, too_near)).step == UnpaidStep.WARN
    assert unpaid_decision(_facts(DELETED_ON + A_DAY, too_near)).step == UnpaidStep.DELETE


def test_a_later_day_named_to_the_person_is_kept() -> None:
    later = _told(WARNED_ON + A_DAY, DELETED_ON + A_DAY, is_last_warning=False)
    decision = unpaid_decision(_facts(DELETED_ON, LAST_WARNING, later))
    assert decision == _neither(UnpaidReason.TOLD_AND_WAITING, DELETED_ON + A_DAY)


def test_the_7_days_count_from_the_persons_own_day() -> None:
    late_evening_in_utc = datetime(2027, 3, 30, 20, tzinfo=UTC)  # 03:00 on the 31st in Jakarta
    told = DayTold(late_evening_in_utc, DELETED_ON - A_DAY, is_last_warning=True)
    assert unpaid_decision(_facts(DELETED_ON, told)).step == UnpaidStep.DELETE
    too_late = DayTold(late_evening_in_utc + A_DAY, DELETED_ON - A_DAY, is_last_warning=True)
    assert unpaid_decision(_facts(DELETED_ON, too_late)).step == UnpaidStep.WARN


# A reply to something they wrote names the day too.


def test_a_reply_that_named_the_day_allows_the_deletion() -> None:
    replied = _told(date(2027, 3, 13), DELETED_ON, is_last_warning=False)
    assert unpaid_decision(_facts(DELETED_ON, replied)) == DELETE


def test_the_last_warning_still_goes_out_after_a_reply_named_the_day() -> None:
    replied = _told(date(2027, 3, 13), DELETED_ON, is_last_warning=False)
    early = unpaid_decision(_facts(WARNED_ON - A_DAY, replied))
    # Two days late with the warning: the reply was in time, so the day it named stands.
    late = unpaid_decision(_facts(WARNED_ON + 2 * A_DAY, replied))
    assert early == _neither(UnpaidReason.TOLD_AND_WAITING, DELETED_ON)
    assert late == _warn(UnpaidReason.LAST_WARNING_DUE, DELETED_ON)


# A proof turned down, or an approval undone.


TURNED_DOWN_AT = _noon(date(2027, 4, 5))
NEW_DAY = date(2027, 4, 12)  # 7 days later


def test_a_payment_turned_down_moves_the_day_and_brings_a_new_warning_at_once() -> None:
    facts = _facts(date(2027, 4, 5), LAST_WARNING, turned_down_at=TURNED_DOWN_AT)
    assert unpaid_decision(facts) == _warn(UnpaidReason.WARNING_TOO_OLD, NEW_DAY)


def test_a_day_told_before_a_payment_was_turned_down_never_allows_a_deletion() -> None:
    that_morning = DayTold(TURNED_DOWN_AT - timedelta(minutes=1), NEW_DAY, is_last_warning=True)
    # Written before the decision, but it arrived after it.
    on_its_way = DayTold(TURNED_DOWN_AT + timedelta(minutes=1), NEW_DAY, is_last_warning=True)
    for told_before in (LAST_WARNING, that_morning, on_its_way):
        facts = _facts(NEW_DAY, told_before, turned_down_at=TURNED_DOWN_AT)
        assert unpaid_decision(facts).step == UnpaidStep.WARN


def test_a_day_told_after_a_payment_was_turned_down_allows_the_deletion() -> None:
    a_minute_later = DayTold(
        TURNED_DOWN_AT + timedelta(minutes=1), NEW_DAY, True, turned_down_at=TURNED_DOWN_AT
    )
    waiting, due = [
        unpaid_decision(_facts(day, LAST_WARNING, a_minute_later, turned_down_at=TURNED_DOWN_AT))
        for day in (NEW_DAY - A_DAY, NEW_DAY)
    ]
    assert waiting == _neither(UnpaidReason.TOLD_AND_WAITING, NEW_DAY)
    assert due.step == UnpaidStep.DELETE


def test_a_payment_turned_down_early_in_the_freeze_changes_nothing() -> None:
    turned_down_at = _noon(FROZEN_FROM)
    warned = _told(WARNED_ON, DELETED_ON, turned_down_at=turned_down_at)
    facts = _facts(DELETED_ON, warned, turned_down_at=turned_down_at)
    assert unpaid_decision(facts) == DELETE


def test_the_first_last_warning_is_still_owed_after_a_reply_and_a_payment_turned_down() -> None:
    # Only a reply named the day, so the warning due is their first, not a repeat.
    replied = _told(date(2027, 3, 13), DELETED_ON, is_last_warning=False)
    facts = _facts(WARNED_ON, replied, turned_down_at=_noon(date(2027, 3, 20)))
    assert unpaid_decision(facts) == _warn(UnpaidReason.LAST_WARNING_DUE, DELETED_ON)


# The job didn't run, plans were off, or the cap was full.


def test_a_late_job_still_deletes_up_to_7_days_past_the_named_day() -> None:
    assert unpaid_decision(_facts(DELETED_ON + 7 * A_DAY, LAST_WARNING)) == DELETE


def test_more_than_7_days_past_the_named_day_brings_a_new_warning_and_a_new_day() -> None:
    today = DELETED_ON + 8 * A_DAY
    new_day = today + timedelta(days=7)
    assert unpaid_decision(_facts(today, LAST_WARNING)) == _warn(
        UnpaidReason.WARNING_TOO_OLD, new_day
    )
    warned_again = _told(today, new_day)
    waiting = unpaid_decision(_facts(new_day - A_DAY, LAST_WARNING, warned_again))
    due = unpaid_decision(_facts(new_day, LAST_WARNING, warned_again))
    assert (waiting.step, due.step) == (UnpaidStep.NEITHER, UnpaidStep.DELETE)


# Whatever the dates.


def test_no_mix_of_dates_deletes_sooner_than_the_rules_allow() -> None:
    week = timedelta(days=7)
    offsets = [timedelta(days=days) for days in range(-12, 24, 3)]
    for told_on, named, turned_down, late in product(offsets, offsets, offsets, offsets):
        turned_down_at = _noon(DELETED_ON + turned_down)
        known = turned_down_at if told_on > turned_down else None
        told = _told(DELETED_ON + told_on, DELETED_ON + named, turned_down_at=known)
        facts = _facts(DELETED_ON + late, told, turned_down_at=turned_down_at)
        if unpaid_decision(facts).step != UnpaidStep.DELETE:
            continue
        today = facts.plan.today if facts.plan else DELETED_ON
        assert today >= max(DELETED_ON, told.named_day, DELETED_ON + told_on + week)
        assert today >= DELETED_ON + turned_down + week
        assert told_on > turned_down
        assert today <= told.named_day + week


@pytest.mark.parametrize("days_the_job_missed", [0, 5, 20])
def test_someone_warned_as_told_to_is_deleted_on_the_last_day_named(
    days_the_job_missed: int,
) -> None:
    told: list[DayTold] = []
    today = WARNED_ON + timedelta(days=days_the_job_missed)
    while (decision := unpaid_decision(_facts(today, *told))).step != UnpaidStep.DELETE:
        if decision.step == UnpaidStep.WARN and decision.deletes_on is not None:
            told.append(_told(today, decision.deletes_on))
        today += A_DAY
    assert [each.named_day for each in told] == [today]
