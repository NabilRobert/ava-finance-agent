"""The days a text may name to someone who hasn't paid (D160): when the account freezes, and
when it is deleted, or that no day can be named.

The deletion day comes from the decision the deletion job acts on (unpaid_decision.py), so
nobody is deleted before a day a text names, and no text names one that has passed. The day can
move later: until a warning has reached them, it is always 7 days away or more. Everything
that names the day reads it here: the refusal and both chats' frozen replies, GET /v1/plan, the
reminders on every channel, a payment turned down or an approval undone, and the admin's list.
"""

import uuid
from dataclasses import dataclass
from datetime import date, datetime

from sqlalchemy.ext.asyncio import AsyncConnection

from ava.plans.unpaid_decision import UnpaidFacts, unpaid_decision
from ava.plans.unpaid_facts import unpaid_facts


@dataclass(frozen=True)
class NamedDays:
    """What a text may say now."""

    frozen_on: date  # the first frozen day; still to come until the extra days are over
    # None: say that the account is deleted if it stays unpaid, without a day. It is held (a
    # proof waits, say), or its day has passed and the job will act on it.
    deleted_on: date | None
    # What `deleted_on` was worked out from: kept with the day once a text told it to them
    # (unpaid_facts.py: record_day_told). None: the wait never started over.
    restarted_at: datetime | None = None


def named_days(facts: UnpaidFacts) -> NamedDays | None:
    """None: a test user, or plans are off, so there is no freeze and no deletion."""
    plan = facts.plan
    if plan is None or plan.unpaid is None:
        return None
    if plan.reason != "unpaid":
        return NamedDays(plan.unpaid.frozen_on, plan.unpaid.deleted_on)
    deletes_on = unpaid_decision(facts).deletes_on
    if deletes_on is not None and deletes_on < plan.today:
        deletes_on = None
    return NamedDays(plan.unpaid.frozen_on, deletes_on, facts.restarted_at)


async def named_days_of(
    connection: AsyncConnection, user_id: uuid.UUID, now: datetime, starts_on: date | None
) -> NamedDays | None:
    """`named_days` of someone who exists, at `now`."""
    return named_days(await unpaid_facts(connection, user_id, now, starts_on))


async def deletion_day_if_frozen(
    connection: AsyncConnection, user_id: uuid.UUID, now: datetime, starts_on: date | None
) -> date | None:
    """What the message about a payment turned down or an approval undone names. None: the
    account isn't frozen for not paying, or no day can be named (another proof waits, say)."""
    facts = await unpaid_facts(connection, user_id, now, starts_on)
    days = named_days(facts)
    if facts.plan is None or facts.plan.reason != "unpaid" or days is None:
        return None
    return days.deleted_on
