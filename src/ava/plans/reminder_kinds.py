"""The three reminders a plan's end brings (D137), as stored in `plan_reminders`."""

from enum import StrEnum


class ReminderKind(StrEnum):
    ENDS_SOON = "ends_soon"  # from 3 days before the last day
    LAST_DAY = "last_day"  # on the last day; the 3 days' grace follow
    ON_GRATIS = "on_gratis"  # the day after the grace: now on Gratis
