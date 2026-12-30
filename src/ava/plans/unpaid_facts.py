"""Reading and keeping what the decision about an unpaid account needs (D160).

`unpaid_facts` gathers one person's plan, their pause, the last payment turned down and the
deletion days they were told; plans/unpaid_decision.py decides from those. Whatever tells a
frozen person their deletion day calls `record_day_told` once it reached them, and only then:
a day that never arrived must not count as a warning.
"""

import uuid
from datetime import date, datetime

from sqlalchemy import and_, case, false, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.payment_tables import payment_requests
from ava.content.unpaid_tables import deletion_days_told
from ava.payments.vocabulary import RequestState
from ava.people.freezing import is_frozen
from ava.plans.plan_on import plan_on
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
        turned_down_at=await _turned_down_at(connection, user_id),
        days_told=await _days_told(connection, user_id),
    )


async def record_day_told(
    connection: AsyncConnection,
    user_id: uuid.UUID,
    named_day: date,
    now: datetime,
    *,
    is_last_warning: bool,
) -> None:
    """Keeps that `named_day` reached the person. The first time stays, however often a reply
    names the same day again: the 7 days before a deletion count from it. But once a payment
    was turned down since, what they were told before no longer counts, so the day starts over
    from now (bug 266)."""
    warned_at = now if is_last_warning else None
    new = insert(deletion_days_told).values(
        user_id=user_id, named_day=named_day, told_at=now, last_warning_at=warned_at
    )
    kept = deletion_days_told.c
    turned_down_at = await _turned_down_at(connection, user_id)
    starts_over = false() if turned_down_at is None else kept.told_at <= turned_down_at
    first_warning = func.coalesce(kept.last_warning_at, new.excluded.last_warning_at)
    await connection.execute(
        new.on_conflict_do_update(
            index_elements=[kept.user_id, kept.named_day],
            set_={
                "told_at": case((starts_over, new.excluded.told_at), else_=kept.told_at),
                "last_warning_at": case(
                    (starts_over, new.excluded.last_warning_at), else_=first_warning
                ),
            },
        )
    )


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
        )
        for row in rows
    ]
