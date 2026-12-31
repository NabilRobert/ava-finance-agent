"""Which plan a person is on at a moment (D129, D160).

There is no free plan (D160). A test user (`users.is_test_user`, everyone there at the
January deploy) is on Pribadi and never pays. Everyone else has one free month of Pribadi
from the day they join, or from the day plans start if that is later, worked out from
`users.created_at` with no row written. Paid periods follow, and 3 extra days after each
end (GRACE). After those, with nothing paid: unpaid, frozen for not paying, and deleted 30
days later (plans/unpaid.py), unless a proof waits for the admin. Days are the person's
own (their time zone, D43).

Before plans start (`plans_start_on` unset or still to come) there is no plan at all:
`plan_on` gives None and every limit stays as it was.
"""

import calendar
import uuid
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from typing import Final, Literal
from zoneinfo import ZoneInfo

from sqlalchemy import ColumnElement, Exists, and_, exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.payment_tables import payment_requests
from ava.content.plan_tables import paid_periods
from ava.content.tables import users
from ava.payments.vocabulary import RequestState
from ava.people.default_zone import DEFAULT_TIME_ZONE
from ava.plans.catalog import PlanName
from ava.plans.unpaid import GRACE_DAYS, UnpaidDates, unpaid_dates

GRACE: Final = timedelta(days=GRACE_DAYS)  # after a paid period or the free month ends

# A request in these waits for the admin, or for its paid days to start: the person did their
# part, so no freeze or deletion for not paying comes while one is open (D160).
PaymentWaiting = Literal["check", "start"]
PROOF_WAITING_STATES: Final = (RequestState.PROOF_SENT, RequestState.APPROVED)

# Why the person is on their plan: a paid period, the free month, the 3 extra days after
# either, unpaid (frozen for not paying unless a proof waits, D160), or a test user (D160).
type PlanReason = Literal["paid", "free_month", "grace", "unpaid", "test_user"]


@dataclass(frozen=True)
class PlanToday:
    plan: PlanName
    reason: PlanReason
    # The last day of Pribadi, paid periods that follow on without a gap included; in the
    # extra days and while unpaid, the day it ended. None for a test user.
    ends_on: date | None
    today: date  # the person's own day
    zone: ZoneInfo
    # D160: when the account freezes for not paying and is deleted, if nothing more is paid;
    # past while unpaid. None for a test user.
    unpaid: UnpaidDates | None = None
    # D160: a payment waits, which stops the freeze and the deletion (bug 276): "check", a
    # proof the admin has yet to look at; "start", approved and its days still to come; both
    # say "check". None: nothing waits. Only the words tell the two apart.
    payment_waiting: PaymentWaiting | None = None
    is_test_user: bool = False  # users.is_test_user (D160): never pays, frozen or deleted
    # D160: `ends_on` is a free month cut short, as one was used before on these identifiers
    # (users.free_month_ends_on, plans/free_month_list.py).
    is_free_month_used: bool = False
    # The free month's last day, so paid days that follow it can be told apart (D160); before
    # its first day when a used one left none. None for a test user.
    free_month_ends_on: date | None = None

    @property
    def is_payment_waiting(self) -> bool:
        return self.payment_waiting is not None

    @property
    def is_frozen_for_not_paying(self) -> bool:
        """D160: no longer while a payment waits, though the plan is still unpaid."""
        return self.reason == "unpaid" and not self.is_payment_waiting


def last_day_of_month_from(first_day: date) -> date:
    """The last day of one month that starts on `first_day`: the day before the same day of
    the next month, or the next month's last day when it has no such day (31 January runs
    to 28 February)."""
    year, month = (
        (first_day.year + 1, 1) if first_day.month == 12 else (first_day.year, first_day.month + 1)
    )
    days_in_next = calendar.monthrange(year, month)[1]
    if first_day.day > days_in_next:
        return date(year, month, days_in_next)
    return date(year, month, first_day.day) - timedelta(days=1)


def plans_are_on(starts_on: date | None, today: date) -> bool:
    return starts_on is not None and today >= starts_on


async def plan_on(
    connection: AsyncConnection, user_id: uuid.UUID, now: datetime, starts_on: date | None
) -> PlanToday | None:
    """The person's plan at `now`; None before plans start."""
    person = (
        await connection.execute(
            select(
                users.c.time_zone,
                users.c.created_at,
                users.c.is_test_user,
                users.c.free_month_ends_on,
            ).where(users.c.user_id == user_id)
        )
    ).one()
    zone = ZoneInfo(person.time_zone or DEFAULT_TIME_ZONE)
    today = now.astimezone(zone).date()
    if starts_on is None or not plans_are_on(starts_on, today):
        return None
    if person.is_test_user:
        return PlanToday(PlanName.PRIBADI, "test_user", None, today, zone, is_test_user=True)
    first_day = max(person.created_at.astimezone(zone).date(), starts_on)
    free_month = (first_day, _free_month_end(first_day, person.free_month_ends_on))
    found = _plan_from(_joined([*await _paid_stretches(connection, user_id), free_month]), today)
    if found.reason == "paid" and today <= free_month[1]:
        found = replace(found, reason="free_month")
    # Bug 265: for every reason, as the web and chats read it as "a proof waits".
    waiting = await _payment_waiting(connection, user_id, today)
    is_used = _is_cut(first_day, person.free_month_ends_on) and found.ends_on == free_month[1]
    return PlanToday(
        found.plan,
        found.reason,
        found.ends_on,
        today,
        zone,
        found.unpaid,
        waiting,
        is_free_month_used=is_used,
        free_month_ends_on=free_month[1],
    )


async def is_frozen_for_not_paying(
    connection: AsyncConnection, user_id: uuid.UUID, now: datetime, starts_on: date | None
) -> bool:
    """For what Yosan would send by itself: nothing goes to a frozen account but what is about
    its plan (D160). The admin's Freeze is `not_frozen` (people/freezing.py)."""
    plan = await plan_on(connection, user_id, now, starts_on)
    return plan is not None and plan.is_frozen_for_not_paying


def _free_month_end(first_day: date, used_on: date | None) -> date:
    """A month from the first day, or less for someone whose free month was used before
    (plans/free_month_list.py): it ended the day before the match. Never before the day
    before its first day, so a match stored while plans were off still leaves everyone the
    extra days, not a freeze on the first day of plans."""
    full = last_day_of_month_from(first_day)
    if used_on is None:
        return full
    return max(min(full, used_on), first_day - timedelta(days=1))


def _is_cut(first_day: date, used_on: date | None) -> bool:
    """The free month ended early: a match stored after it ended by itself cuts nothing."""
    return used_on is not None and used_on < last_day_of_month_from(first_day)


def proof_waits(user_id: ColumnElement[uuid.UUID], today: ColumnElement[date]) -> Exists:
    """A proof sent, or approved and not yet begun on the person's `today`: no freeze, no
    reminder (D160). From its first day the paid days say it, so an approval nobody read since
    (still "approved") doesn't hold the account open for ever (bug 277)."""
    return exists().where(
        payment_requests.c.user_id == user_id,
        or_(
            payment_requests.c.state == RequestState.PROOF_SENT,
            (payment_requests.c.state == RequestState.APPROVED)
            & (payment_requests.c.starts_by > today),
        ),
    )


@dataclass(frozen=True)
class _Found:
    plan: PlanName
    reason: PlanReason
    ends_on: date
    unpaid: UnpaidDates


async def _paid_stretches(
    connection: AsyncConnection, user_id: uuid.UUID
) -> list[tuple[date, date]]:
    """Every paid period of the person's: the newest end, however long ago, names the days
    an unpaid account freezes and is deleted."""
    rows = await connection.execute(
        select(paid_periods.c.first_day, paid_periods.c.last_day).where(
            paid_periods.c.user_id == user_id, paid_periods.c.plan == PlanName.PRIBADI
        )
    )
    return [(row.first_day, row.last_day) for row in rows]


async def _payment_waiting(
    connection: AsyncConnection, user_id: uuid.UUID, today: date
) -> PaymentWaiting | None:
    """What stops the freeze and the deletion (D160); None: nothing waits."""
    rows = await connection.execute(
        select(payment_requests.c.state, payment_requests.c.starts_by).where(
            payment_requests.c.user_id == user_id,
            payment_requests.c.state.in_(PROOF_WAITING_STATES),
        )
    )
    waiting = {row.state for row in rows if _is_still_waiting(row.state, row.starts_by, today)}
    return _waiting_for(waiting)


async def turned_down_at(connection: AsyncConnection, user_id: uuid.UUID) -> datetime | None:
    """The newest proof turned down or approval undone; None: there was none. The deletion
    waits a week after it (plans/unpaid_facts.py: _restarted_at).

    A request cancelled after its proof was sent counts too (bug 278): cancelling writes over
    the time it was turned down, and must not bring the deletion forward, even into the past."""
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


def _is_still_waiting(state: RequestState, starts_by: date | None, today: date) -> bool:
    """An approval waits only until its days begin (bug 277); then they say it."""
    if state != RequestState.APPROVED:
        return True
    return starts_by is not None and starts_by > today


def _waiting_for(states: set[RequestState]) -> PaymentWaiting | None:
    if RequestState.PROOF_SENT in states:
        return "check"
    return "start" if RequestState.APPROVED in states else None


def _joined(stretches: list[tuple[date, date]]) -> list[tuple[date, date]]:
    """Stretches that touch or overlap made one: a period paid early follows on."""
    joined: list[tuple[date, date]] = []
    for first, last in sorted(stretches):
        if joined and first <= joined[-1][1] + timedelta(days=1):
            joined[-1] = (joined[-1][0], max(joined[-1][1], last))
        else:
            joined.append((first, last))
    return joined


def _plan_from(stretches: list[tuple[date, date]], today: date) -> _Found:
    """Paid while a stretch covers today; else the extra days or unpaid, counted from the
    newest end before today. The free month is a stretch, so one has begun by today, except
    when `now` is from before the account was made (a clock behind): that counts as the
    free month's first stretch."""
    for first, last in stretches:
        if first <= today <= last:
            return _Found(PlanName.PRIBADI, "paid", last, unpaid_dates(last))
    if today < stretches[0][0]:
        first_end = stretches[0][1]
        return _Found(PlanName.PRIBADI, "paid", first_end, unpaid_dates(first_end))
    ended = max(last for _, last in stretches if last < today)
    reason: PlanReason = "grace" if today <= ended + GRACE else "unpaid"
    return _Found(PlanName.PRIBADI, reason, ended, unpaid_dates(ended))
