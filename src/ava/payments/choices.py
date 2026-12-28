"""The lengths a person can sign up for, with what each costs and when it would run (D132).

The days come from the functions the approval itself uses (periods.py), so what someone
reads before signing up is what they get.
"""

import uuid
from dataclasses import dataclass
from datetime import date, datetime

from sqlalchemy.ext.asyncio import AsyncConnection

from ava.payments.periods import first_day_from, last_day_after, standing_of
from ava.plans.catalog import PLANS, SIGN_UP_MONTHS, PlanName, price_of


@dataclass(frozen=True)
class Choice:
    """One length of Pribadi."""

    months: int
    amount_minor: int  # whole rupiah (D39)
    currency: str
    # Its paid days if it were approved today. None on Gratis and in the grace, where they
    # depend on the day of the approval.
    first_day: date | None
    ends_on: date | None


async def choices_for(
    connection: AsyncConnection, user_id: uuid.UUID, now: datetime, starts_on: date | None
) -> list[Choice]:
    """Every length sold, shortest first. The person's days are read once for all of them."""
    standing = await standing_of(connection, user_id, now, starts_on)
    is_covered = standing.plan is not None and standing.plan.reason in ("paid", "free_month")
    first_day = first_day_from(standing, standing.today) if is_covered else None
    plan = PLANS[PlanName.PRIBADI]
    return [
        Choice(
            months=months,
            amount_minor=price_of(plan, months),
            currency=plan.currency,
            first_day=first_day,
            ends_on=None if first_day is None else last_day_after(first_day, months),
        )
        for months in SIGN_UP_MONTHS
    ]
