"""The freeze for not paying, and the deletion after it (D160): the days, worked out from a
plan's end like plan_on is, with no stored state that could go stale.

After the free month or a paid stretch ends, the 3 extra days (plan_on.GRACE) follow; the
day after them the account is frozen for not paying, and FROZEN_FOR days after the first
frozen day it is deleted. Joins 5 February: free until 4 March, extra days 5 to 7 March,
frozen from 8 March, deleted 7 April.

A proof turned down or an approval undone moves the deletion to at least
NOTICE_AFTER_A_DECISION after that decision (`deletion_day`), so its message can name a day
still a week away. plan_on applies it, so the API, the refusal and the deletion job all read
the same day.

This freeze is not D102's Freeze, which a person asks for: other words, and paying never
lifts that one. A test user (`users.is_test_user`) is never frozen or deleted for not paying.
"""

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Final

GRACE_DAYS: Final = 3  # the extra days after a plan's end (plan_on.GRACE)
FROZEN_FOR: Final = timedelta(days=30)  # from the first frozen day to the deletion
NOTICE_AFTER_A_DECISION: Final = timedelta(days=7)  # a proof turned down, an approval undone


@dataclass(frozen=True)
class UnpaidDates:
    """When an account freezes for not paying, and when it is deleted if still unpaid."""

    frozen_on: date  # the first frozen day: the day after the extra days
    deleted_on: date  # the day it and its data are deleted


def unpaid_dates(ends_on: date) -> UnpaidDates:
    """The days after a plan whose last day is `ends_on`."""
    frozen_on = ends_on + timedelta(days=GRACE_DAYS + 1)
    return UnpaidDates(frozen_on=frozen_on, deleted_on=frozen_on + FROZEN_FOR)


def deletion_day(dates: UnpaidDates, turned_down_on: date | None) -> date:
    """The day an unpaid account is deleted: `deleted_on`, or later when the person's last
    proof was turned down or approval undone on `turned_down_on` (their day; None for
    neither): at least NOTICE_AFTER_A_DECISION after it."""
    if turned_down_on is None:
        return dates.deleted_on
    return max(dates.deleted_on, turned_down_on + NOTICE_AFTER_A_DECISION)
