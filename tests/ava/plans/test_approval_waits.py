"""How long an approval holds an account open (src/ava/plans/plan_on.py, bug 277): only until
its paid days begin, whether or not anybody read a page that settles the request to active.
From then the paid days say it, so reminders come and the freeze follows as for anyone."""

import uuid
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select

from ava.content.payment_tables import payment_requests
from ava.content.reminder_tables import plan_reminders
from ava.payments.decisions import approve
from ava.payments.vocabulary import RequestState
from ava.plans.plan_on import PlanToday, plan_on
from ava.plans.reminder_kinds import ReminderKind
from ava.plans.reminder_loop import write_reminders_now
from ava.plans.reminder_reads import owed_web_reminder

from ...conftest import Databases
from ...support.plans import ask_for_a_renewal, person_who_joined

STARTS_ON = date(2027, 2, 1)
JOINED_BEFORE = datetime(2027, 1, 10, tzinfo=UTC)  # free to 28 February, frozen from 4 March
WIB = ZoneInfo("Asia/Jakarta")


def _at(day: date, hour: int = 9) -> datetime:
    return datetime(day.year, day.month, day.day, hour, tzinfo=WIB).astimezone(UTC)


async def _approved_on(databases: Databases, day: date) -> uuid.UUID:
    """Someone who joined before plans started, their renewal approved on `day`; the request
    is never settled, as when nobody opens a payments page."""
    user_id = await person_who_joined(databases, JOINED_BEFORE)
    await ask_for_a_renewal(databases, user_id, RequestState.PROOF_SENT, _at(day))
    async with databases.owner.connect() as connection:
        request_id = await connection.scalar(
            select(payment_requests.c.request_id).where(payment_requests.c.user_id == user_id)
        )
    assert request_id is not None
    async with databases.app.begin() as connection:
        await approve(connection, request_id, _at(day), STARTS_ON)
    return user_id


async def _on(databases: Databases, user_id: uuid.UUID, day: date) -> PlanToday:
    async with databases.app.connect() as connection:
        today = await plan_on(connection, user_id, _at(day), STARTS_ON)
    assert today is not None
    return today


async def test_an_approval_in_the_free_month_stops_waiting_when_its_days_begin(
    databases: Databases,
) -> None:
    user_id = await _approved_on(databases, date(2027, 2, 20))  # paid 1 to 31 March
    seen = [await _on(databases, user_id, day) for day in _days()]
    assert [(each.reason, each.payment_waiting) for each in seen] == [
        ("free_month", "start"),  # approved, its days to come
        ("paid", None),  # the first paid day
        ("grace", None),  # the extra days after 31 March
        ("unpaid", None),  # frozen
    ]


def _days() -> list[date]:
    return [date(2027, 2, 20), date(2027, 3, 1), date(2027, 4, 2), date(2027, 4, 10)]


async def test_its_end_is_reminded_though_the_request_still_reads_approved(
    databases: Databases,
) -> None:
    user_id = await _approved_on(databases, date(2027, 2, 20))
    await write_reminders_now(databases.app, STARTS_ON, _at(date(2027, 3, 28)))
    async with databases.app.connect() as connection:
        kinds = await connection.scalars(
            select(plan_reminders.c.kind).where(plan_reminders.c.user_id == user_id)
        )
        assert list(kinds) == [ReminderKind.ENDS_SOON]
        shown = await owed_web_reminder(connection, user_id, _at(date(2027, 3, 28)))
    assert shown is not None and shown.kind == ReminderKind.ENDS_SOON


async def test_a_frozen_account_is_open_every_day_from_its_approval(
    databases: Databases,
) -> None:
    approved_on = date(2027, 3, 10)  # frozen since 4 March; days begin on the 13th by themselves
    user_id = await _approved_on(databases, approved_on)
    days = [approved_on + timedelta(days=offset) for offset in range(4)]
    seen = [await _on(databases, user_id, day) for day in days]
    assert [(each.reason, each.payment_waiting) for each in seen] == [
        ("unpaid", "start"),
        ("unpaid", "start"),
        ("unpaid", "start"),
        ("paid", None),
    ]
