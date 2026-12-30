"""Made-up people whose account stayed unpaid (D160), for the tests of the deletion job.

`UNPAID_SINCE` is the brief's example: free until 4 March 2027, frozen from 8 March, deleted
on 7 April. Every one of them exists only in a test's own throwaway database."""

import uuid
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import insert, update

from ava.content.payment_tables import payment_requests
from ava.content.tables import users
from ava.payments.vocabulary import RequestState
from ava.plans.catalog import PlanName
from ava.plans.unpaid_decision import DayTold
from ava.plans.unpaid_facts import record_day_told, unpaid_facts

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
    """The last warning reached them on `told_on`, naming `named`; with Yosan's own login. It
    knew of the payments turned down that the database has by now."""
    now = noon(told_on)
    async with databases.app.begin() as connection:
        facts = await unpaid_facts(connection, user_id, now, STARTS_ON)
        told = DayTold(now, named, is_last_warning=True, restarted_at=facts.restarted_at)
        await record_day_told(connection, user_id, told)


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
    starts_by: date | None = None,
) -> uuid.UUID:
    """A one-month sign-up in `state`; `decided_on` None: nobody has decided. `starts_by`: the
    day an approval's paid days begin, a month after DELETED_ON unless told."""
    request_id = uuid.uuid4()
    is_approved = state == RequestState.APPROVED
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
                # An approved request always has both.
                code=str(10_000 + request_id.int % 89_999) if is_approved else None,
                starts_by=(starts_by or DELETED_ON + timedelta(days=30)) if is_approved else None,
                decided_at=None if decided_on is None else noon(decided_on),
            )
        )
    return request_id
