"""Reading and keeping what the decision about an unpaid account needs (D160).

`unpaid_facts` gathers one person's plan, their pause, when the wait before a deletion last
started over and the deletion days they were told; plans/unpaid_decision.py decides from those.
Whatever tells a frozen person their deletion day calls `record_day_told` once it reached them,
and only then: a day that never arrived must not count as a warning. It passes the
`restarted_at` its text was written with, so whatever starts the wait over in between voids the
text, whatever the clocks say.
"""

import uuid
from datetime import date, datetime

from sqlalchemy import ColumnElement, and_, case, func, literal_column, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.payment_tables import payment_requests
from ava.content.unpaid_tables import deletion_days_told, unpaid_holds_ended
from ava.payments.vocabulary import RequestState
from ava.people.freezing import is_frozen
from ava.plans.plan_on import plan_on
from ava.plans.plans_switch import plans_on_again_at
from ava.plans.unpaid_decision import DayTold, UnpaidFacts


async def unpaid_facts(
    connection: AsyncConnection, user_id: uuid.UUID, now: datetime, starts_on: date | None
) -> UnpaidFacts:
    """What `unpaid_decision` reads, for someone who exists. `starts_on` None: plans are off."""
    plan = await plan_on(connection, user_id, now, starts_on)
    if plan is None or plan.reason != "unpaid":  # nothing else is asked of them
        return UnpaidFacts(plan, starts_on, False, None, ())
    return UnpaidFacts(
        plan=plan,
        plans_start_on=starts_on,
        is_paused_at_request=await is_frozen(connection, user_id),
        restarted_at=await _restarted_at(connection, user_id),
        days_told=await _days_told(connection, user_id),
    )


async def record_day_told(connection: AsyncConnection, user_id: uuid.UUID, told: DayTold) -> None:
    """Keeps that a text naming `told.named_day` reached the person. The first time stays,
    however often a reply names the same day again: the 7 days before a deletion count from it.
    But a text written after the wait started over again (bug 266) starts the day over, and one
    written before that changes nothing."""
    new = insert(deletion_days_told).values(
        user_id=user_id,
        named_day=told.named_day,
        told_at=told.told_at,
        last_warning_at=told.told_at if told.is_last_warning else None,
        restarted_at=told.restarted_at,
    )
    kept = deletion_days_told.c
    starts_over = _or_never(new.excluded.restarted_at) > _or_never(kept.restarted_at)
    is_the_same = new.excluded.restarted_at.is_not_distinct_from(kept.restarted_at)
    first_warning = func.coalesce(kept.last_warning_at, new.excluded.last_warning_at)
    await connection.execute(
        new.on_conflict_do_update(
            index_elements=[kept.user_id, kept.named_day],
            set_={
                "told_at": case((starts_over, new.excluded.told_at), else_=kept.told_at),
                "last_warning_at": case(
                    (starts_over, new.excluded.last_warning_at),
                    (is_the_same, first_warning),
                    else_=kept.last_warning_at,
                ),
                "restarted_at": case(
                    (starts_over, new.excluded.restarted_at), else_=kept.restarted_at
                ),
            },
        )
    )


def _or_never(moment: ColumnElement[datetime | None]) -> ColumnElement[datetime | None]:
    """A wait that never started over comes before any that did."""
    return func.coalesce(moment, literal_column("'-infinity'::timestamptz"))


async def _restarted_at(connection: AsyncConnection, user_id: uuid.UUID) -> datetime | None:
    """The newest of a payment turned down, a hold that ended and plans switched on again: in
    all three they could think they were safe (bugs 266, 283). None: none of them happened."""
    hold_ended_at = await connection.scalar(
        select(unpaid_holds_ended.c.ended_at).where(unpaid_holds_ended.c.user_id == user_id)
    )
    moments = [
        await _turned_down_at(connection, user_id),
        hold_ended_at,
        await plans_on_again_at(connection),
    ]
    return max((moment for moment in moments if moment is not None), default=None)


async def _turned_down_at(connection: AsyncConnection, user_id: uuid.UUID) -> datetime | None:
    """The newest proof turned down or approval undone; None: there was none.

    A request they cancelled after sending a proof counts too: cancelling writes over the time
    it was turned down, and must not bring the deletion forward to today."""
    was_cancelled_after_a_proof = and_(
        payment_requests.c.state == RequestState.CANCELLED,
        payment_requests.c.proof_sent_at.is_not(None),
    )
    was_turned_down = payment_requests.c.state.in_((RequestState.REJECTED, RequestState.UNDONE))
    return await connection.scalar(
        select(func.max(payment_requests.c.decided_at)).where(
            payment_requests.c.user_id == user_id,
            or_(was_turned_down, was_cancelled_after_a_proof),
        )
    )


async def _days_told(connection: AsyncConnection, user_id: uuid.UUID) -> list[DayTold]:
    rows = await connection.execute(
        select(deletion_days_told).where(deletion_days_told.c.user_id == user_id)
    )
    return [
        DayTold(
            told_at=row.told_at,
            named_day=row.named_day,
            is_last_warning=row.last_warning_at is not None,
            restarted_at=row.restarted_at,
        )
        for row in rows
    ]
