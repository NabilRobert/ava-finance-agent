"""May an account frozen for not paying be deleted, warned a last time, or neither (D160)?

One pure function, `unpaid_decision`: no database, no clock. The deletion job reads the facts
(plans/unpaid_facts.py), asks here, and asks again under a lock right before it deletes. The
last warning and every text that names the day ask here too, so they can't disagree.

The rules, each on the person's own days:
- Only someone unpaid is ever deleted: never a test user, never while plans are off, while a
  proof waits, or while the account is paused at the person's own request (D102).
- The wait starts over when a proof is turned down or an approval undone, when a hold ends (a
  pause, an undone deletion, a test user) and when plans are switched on again.
- The day is 30 days after the freeze, and at least NOTICE after the wait started over, or a
  later day that was already named to them.
- Nobody is deleted unless they were told a day while frozen, at least NOTICE before. A day
  told in a text written before the wait started over doesn't count: they may have thought
  they had paid, or were safe (bugs 266, 283).
- Dates that can't be right are left to the admin: nobody's plan ends before the first free
  month does. A free month used before (plans/free_month_list.py) is cut to the day before the
  match, so for them it is the day before plans start.
- A day told long ago no longer counts: more than NOTICE past it, they are warned again and get
  a new day.
Whatever isn't clearly allowed is "neither": the account stays as it is.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from enum import StrEnum
from typing import Final

from ava.plans.plan_on import PlanToday, last_day_of_month_from

# Between the last warning and the deletion, and after the wait started over (D160).
NOTICE: Final = timedelta(days=7)


class UnpaidStep(StrEnum):
    """What the job may do with the account today."""

    DELETE = "delete"
    WARN = "warn"  # send the last warning, naming `deletes_on`
    NEITHER = "neither"


class UnpaidReason(StrEnum):
    """Why that step: the job's alerts and the tests read it."""

    PLANS_OFF = "plans_off"
    TEST_USER = "test_user"
    PAID_UP = "paid_up"  # paid, in the free month or in the extra days
    PROOF_WAITING = "proof_waiting"
    PAUSED_AT_REQUEST = "paused_at_request"  # D102's Freeze; the admin decides
    ODD_DATES = "odd_dates"  # the plan ended before any plan could have; the admin looks
    TOO_EARLY = "too_early"  # more than NOTICE before the day
    LAST_WARNING_DUE = "last_warning_due"  # the day is NOTICE away or less
    # They had a last warning, but it no longer counts: its day is more than NOTICE past, or
    # it is from before the wait started over.
    WARNING_TOO_OLD = "warning_too_old"
    TOLD_AND_WAITING = "told_and_waiting"  # they know the day, and it is still to come
    TOLD_AND_DUE = "told_and_due"  # they knew the day in time, and it has come


@dataclass(frozen=True)
class DayTold:
    """A deletion day that reached the person, in the last warning or in a reply."""

    told_at: datetime  # the first time it reached them, for the same `restarted_at`
    named_day: date  # the deletion day it named
    is_last_warning: bool  # False: only a reply to something they wrote
    # UnpaidFacts.restarted_at as it was when the text was written; None: there was none. Not
    # told_at compared with it: a payment turned down while the text was on its way would then
    # look older than the text, say.
    restarted_at: datetime | None = None


@dataclass(frozen=True)
class UnpaidFacts:
    """Everything the decision reads, of one person at one moment."""

    plan: PlanToday | None  # None while plans are off
    plans_start_on: date | None  # None while plans are off
    is_paused_at_request: bool  # D102's Freeze: the person asked for it
    # When the wait last started over (unpaid_facts.py: _restarted_at); None: it never did.
    restarted_at: datetime | None
    days_told: Sequence[DayTold]  # every one on record, older freezes' too


@dataclass(frozen=True)
class UnpaidDecision:
    """What may happen today, and why."""

    step: UnpaidStep
    reason: UnpaidReason
    # The day the account is deleted if nothing changes, and the only day a text may name;
    # None when it won't be deleted for not paying as things stand.
    deletes_on: date | None
    # For an account that is held though it is unpaid: the day it would have gone, so the admin
    # hears of it then and not before. None: it isn't held.
    held_from: date | None = None


def unpaid_decision(facts: UnpaidFacts) -> UnpaidDecision:
    """The step for one account today. Every way out but the last is one where it stays."""
    plan = facts.plan
    if plan is None:
        return _stays(UnpaidReason.PLANS_OFF)
    if plan.is_test_user or plan.reason == "test_user":
        return _stays(UnpaidReason.TEST_USER)
    if plan.reason != "unpaid" or plan.unpaid is None:
        return _stays(UnpaidReason.PAID_UP)
    # A day told in an earlier freeze, before they paid, says nothing about this one.
    frozen_on = plan.unpaid.frozen_on
    told = [each for each in facts.days_told if _day(each.told_at, plan) >= frozen_on]
    planned_day = _planned_day(facts.restarted_at, plan, plan.unpaid.deleted_on, told)
    hold = _hold(facts, plan)
    if hold is not None:
        return UnpaidDecision(UnpaidStep.NEITHER, hold, None, held_from=planned_day)
    counting = [each for each in told if each.restarted_at == facts.restarted_at]
    had_last_warning = any(each.is_last_warning for each in told)
    return _by_warning(plan, planned_day, counting, had_last_warning=had_last_warning)


def is_warning_wanted(decision: UnpaidDecision, *, is_deletion_on: bool) -> bool:
    """While the deletion is switched off, the first warning goes out but no second one: it
    would name day after day on which nothing happens."""
    if decision.step != UnpaidStep.WARN:
        return False
    return is_deletion_on or decision.reason != UnpaidReason.WARNING_TOO_OLD


def _stays(reason: UnpaidReason) -> UnpaidDecision:
    return UnpaidDecision(UnpaidStep.NEITHER, reason, None)


def _hold(facts: UnpaidFacts, plan: PlanToday) -> UnpaidReason | None:
    """Why an unpaid account stays whatever the day; None: nothing holds it."""
    if plan.is_payment_waiting:
        return UnpaidReason.PROOF_WAITING
    if facts.is_paused_at_request:
        return UnpaidReason.PAUSED_AT_REQUEST
    if plan.ends_on is None or facts.plans_start_on is None:
        return UnpaidReason.ODD_DATES
    if plan.ends_on < _earliest_end(
        facts.plans_start_on, is_free_month_used=plan.is_free_month_used
    ):
        return UnpaidReason.ODD_DATES
    return None


def _earliest_end(plans_start_on: date, *, is_free_month_used: bool) -> date:
    """The first day any plan can have ended on."""
    if is_free_month_used:
        return plans_start_on - timedelta(days=1)
    return last_day_of_month_from(plans_start_on)


def _day(moment: datetime, plan: PlanToday) -> date:
    """The person's own day `moment` falls on."""
    return moment.astimezone(plan.zone).date()


def _planned_day(
    restarted_at: datetime | None, plan: PlanToday, deleted_on: date, told: Sequence[DayTold]
) -> date:
    """Never sooner than any of these: 30 days frozen, NOTICE after a payment was turned
    down, and the latest day the person was told."""
    days = [deleted_on, *(each.named_day for each in told)]
    if restarted_at is not None:
        days.append(_day(restarted_at, plan) + NOTICE)
    return max(days)


def _by_warning(
    plan: PlanToday, planned_day: date, counting: Sequence[DayTold], *, had_last_warning: bool
) -> UnpaidDecision:
    """`counting`: the days told since the wait last started over, the only ones that allow a
    deletion. `had_last_warning`: also before that, so a new one is the second."""
    today = plan.today
    acting_on = max(planned_day, today)  # late, when the job didn't run or its cap was full
    covering = [
        each for each in counting if _covers(_day(each.told_at, plan), each.named_day, acting_on)
    ]
    if not covering:
        if acting_on - today > NOTICE:
            return UnpaidDecision(UnpaidStep.NEITHER, UnpaidReason.TOO_EARLY, planned_day)
        reason = UnpaidReason.WARNING_TOO_OLD if had_last_warning else UnpaidReason.LAST_WARNING_DUE
        return UnpaidDecision(UnpaidStep.WARN, reason, max(planned_day, today + NOTICE))
    if today >= planned_day:
        return UnpaidDecision(UnpaidStep.DELETE, UnpaidReason.TOLD_AND_DUE, planned_day)
    has_last_warning = any(each.is_last_warning for each in covering)
    if planned_day - today <= NOTICE and not has_last_warning:
        # A reply named the day already, so the day stands; the last warning still goes out.
        return UnpaidDecision(UnpaidStep.WARN, UnpaidReason.LAST_WARNING_DUE, planned_day)
    return UnpaidDecision(UnpaidStep.NEITHER, UnpaidReason.TOLD_AND_WAITING, planned_day)


def _covers(told_on: date, named_day: date, day: date) -> bool:
    """Whether what the person was told allows a deletion on `day`: told at least NOTICE
    before it, and the day named then is at most NOTICE past. (`day` is never before a named
    day: `_planned_day` keeps the latest one.)"""
    return told_on + NOTICE <= day <= named_day + NOTICE
