"""The freeze for not paying, and the deletion after it (D160): the days, worked out from a
plan's end like plan_on is, with no stored state that could go stale.

After the free month or a paid stretch ends, the 3 extra days (plan_on.GRACE) follow; the
day after them the account is frozen for not paying, and FROZEN_FOR days after the first
frozen day it is deleted. Joins 5 February: free until 4 March, extra days 5 to 7 March,
frozen from 8 March, deleted 7 April.

These are the plain days. The day an account is really deleted can be later, after a payment
was turned down or a warning that came late: plans/unpaid_decision.py decides it, and texts
read it through plans/named_days.py.

This freeze is not D102's Freeze, which a person asks for: other words, and paying never
lifts that one. A test user (`users.is_test_user`) is never frozen or deleted for not paying.
"""

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Final

GRACE_DAYS: Final = 3  # the extra days after a plan's end (plan_on.GRACE)
FROZEN_FOR: Final = timedelta(days=30)  # from the first frozen day to the deletion


@dataclass(frozen=True)
class UnpaidDates:
    """When an account freezes for not paying, and when it is deleted if still unpaid."""

    frozen_on: date  # the first frozen day: the day after the extra days
    deleted_on: date  # the first day it and its data may be deleted


def unpaid_dates(ends_on: date) -> UnpaidDates:
    """The days after a plan whose last day is `ends_on`."""
    frozen_on = ends_on + timedelta(days=GRACE_DAYS + 1)
    return UnpaidDates(frozen_on=frozen_on, deleted_on=frozen_on + FROZEN_FOR)
