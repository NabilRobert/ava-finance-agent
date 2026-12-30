"""Made-up people whose account stayed unpaid (D160), for the tests of the deletion job.

`UNPAID_SINCE` is the brief's example: free until 4 March 2027, frozen from 8 March, deleted
on 7 April. Every one of them exists only in a test's own throwaway database."""

import uuid
from dataclasses import replace
from datetime import UTC, date, datetime

import pytest
from sqlalchemy import func, insert, select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.payment_tables import payment_requests
from ava.content.plan_tables import paid_periods
from ava.content.tables import users
from ava.payments.vocabulary import RequestState
from ava.plans.catalog import PlanName
from ava.plans.plan_on import PlanToday, last_day_of_month_from, plan_on
from ava.plans.reminders import WAITING_FOR_THE_ADMIN
from ava.plans.unpaid import unpaid_dates
from ava.plans.unpaid_facts import record_day_told

from ..conftest import Databases
from .plans import person_who_joined

STARTS_ON = date(2027, 2, 1)
JOINED = datetime(2027, 2, 5, 3, tzinfo=UTC)
ENDED_ON = date(2027, 3, 4)
WARNED_ON = date(2027, 3, 31)
DELETED_ON = date(2027, 4, 7)


def noon(day: date) -> datetime:
    """Midday in Jakarta, so the person's day and UTC's are the same."""
    return datetime(day.year, day.month, day.day, 5, tzinfo=UTC)


async def unpaid_person(databases: Databases, *, is_warned: bool = True) -> uuid.UUID:
    """Someone whose free month ended on 4 March; warned on 31 March unless told."""
    user_id = await person_who_joined(databases, JOINED)
    if is_warned:
        await tell_day(databases, user_id, WARNED_ON, DELETED_ON)
    return user_id


async def tell_day(databases: Databases, user_id: uuid.UUID, told_on: date, named: date) -> None:
    """The last warning reached them on `told_on`, naming `named`; with Yosan's own login."""
    async with databases.app.begin() as connection:
        await record_day_told(connection, user_id, named, noon(told_on), is_last_warning=True)


async def set_person(databases: Databases, user_id: uuid.UUID, **changes: object) -> None:
    async with databases.owner.begin() as connection:
        await connection.execute(update(users).where(users.c.user_id == user_id).values(**changes))


async def add_request(
    databases: Databases,
    user_id: uuid.UUID,
    state: RequestState,
    decided_on: date | None = None,
    *,
    has_proof: bool = True,
) -> uuid.UUID:
    """A one-month sign-up in `state`; `decided_on` None: nobody has decided."""
    request_id = uuid.uuid4()
    async with databases.owner.begin() as connection:
        await connection.execute(
            insert(payment_requests).values(
                request_id=request_id,
                user_id=user_id,
                plan=PlanName.PRIBADI,
                months=1,
                amount_minor=40_000,
                currency="IDR",
                state=state,
                created_at=noon(ENDED_ON),
                proof_sent_at=noon(ENDED_ON) if has_proof else None,
                decided_at=None if decided_on is None else noon(decided_on),
            )
        )
    return request_id


async def plan_after_the_core(
    connection: AsyncConnection, user_id: uuid.UUID, now: datetime, starts_on: date | None
) -> PlanToday | None:
    """Stand-in until D160's core is merged into this branch: `plan_on` as it will answer,
    "unpaid" where it says "gratis" today. Delete it, and `use_core_plans`, with that merge."""
    found = await plan_on(connection, user_id, now, starts_on)
    if found is None or found.is_test_user or found.reason != "gratis" or starts_on is None:
        return found
    joined = await connection.scalar(select(users.c.created_at).where(users.c.user_id == user_id))
    paid_until = await connection.scalar(
        select(func.max(paid_periods.c.last_day)).where(paid_periods.c.user_id == user_id)
    )
    assert joined is not None
    free_until = last_day_of_month_from(max(joined.astimezone(found.zone).date(), starts_on))
    ends_on = max(free_until, paid_until or free_until)
    waiting = await connection.scalar(
        select(payment_requests.c.request_id).where(
            payment_requests.c.user_id == user_id,
            payment_requests.c.state.in_(WAITING_FOR_THE_ADMIN),
        )
    )
    return replace(
        found,
        reason="unpaid",
        ends_on=ends_on,
        unpaid=unpaid_dates(ends_on),
        is_proof_waiting=waiting is not None,
    )


def use_core_plans(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("ava.plans.unpaid_facts.plan_on", plan_after_the_core)
