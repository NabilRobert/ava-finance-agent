"""The reminders a plan's end brings (D137, D160), as stored in `plan_reminders`.

D160 makes them daily, from 3 days before the end to the last extra day, each naming the
day the account freezes and the day it is deleted, adds one last warning before the
deletion, and tells a plan's start the same ways. `on_gratis` goes with D160's core."""

from enum import StrEnum


class ReminderKind(StrEnum):
    ENDS_SOON = "ends_soon"  # from 3 days before the last day
    LAST_DAY = "last_day"  # on the last day; the 3 days' grace follow
    ON_GRATIS = "on_gratis"  # no longer owed since D160 (no free plan); kept for old rows
    EXTRA_DAY = "extra_day"  # D160: the first and second of the 3 extra days
    LAST_EXTRA_DAY = "last_extra_day"  # D160: the account freezes tomorrow
    # D160: once, 7 days before the deletion, while frozen: the only thing Yosan starts then.
    BEFORE_DELETION = "before_deletion"
    # D160: a paid plan began (`ends_on` is its last day), or a frozen account is open again.
    PLAN_STARTED = "plan_started"
    ACTIVE_AGAIN = "active_again"


# The notices that a plan began, or a frozen account opened again (plans/plan_starts.py).
PLAN_STARTS = (ReminderKind.PLAN_STARTED, ReminderKind.ACTIVE_AGAIN)
