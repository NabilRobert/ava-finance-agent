"""Which reminders a plan's end brings, and writing them down once (src/ava/plans/reminders.py,
D137): 3 days before the last day, on it, and the day after the grace, from 08:00 in the
person's zone; none once the plan goes on or a renewal waits for the admin."""

import uuid
from datetime import UTC, date, datetime, time
from zoneinfo import ZoneInfo

from sqlalchemy import select, update

from ava.content.bell_tables import person_notices
from ava.content.reminder_tables import plan_reminders
from ava.content.tables import users
from ava.payments.vocabulary import RequestState
from ava.plans.catalog import PlanName
from ava.plans.plan_on import PlanReason, PlanToday
from ava.plans.reminder_kinds import ReminderKind
from ava.plans.reminders import OwedReminder, reminder_owed, write_owed_reminders

from ...conftest import Databases
from ...support.plans import add_paid_period, ask_for_a_renewal, person_who_joined

STARTS_ON = date(2027, 2, 1)  # the free month runs to 28 February
JOINED_BEFORE = datetime(2027, 1, 10, tzinfo=UTC)
JOINED_AFTER = datetime(2027, 2, 10, tzinfo=UTC)
PAID_ENDS = date(2027, 3, 20)
WIB = ZoneInfo("Asia/Jakarta")
MORNING = time(9)


def _at(day: date, hour: int = 9) -> datetime:
    """That hour of that day in Jakarta, as Ava's clock gives it."""
    return datetime(day.year, day.month, day.day, hour, tzinfo=WIB).astimezone(UTC)


ASKED_AT = _at(date(2027, 3, 18))  # the renewal, two days before the end


def _plan(reason: PlanReason, today: date, ends_on: date | None) -> PlanToday:
    plan = PlanName.GRATIS if reason == "gratis" else PlanName.PRIBADI
    return PlanToday(plan, reason, ends_on, today, WIB)


async def _paying(databases: Databases) -> uuid.UUID:
    user_id = await person_who_joined(databases, JOINED_AFTER)
    await add_paid_period(databases, user_id, date(2027, 2, 21), PAID_ENDS)
    return user_id


async def _write(databases: Databases, now: datetime) -> int:
    async with databases.app.begin() as connection:
        return await write_owed_reminders(connection, now, STARTS_ON)


async def _written(databases: Databases, user_id: uuid.UUID) -> list[OwedReminder]:
    async with databases.app.connect() as connection:
        rows = await connection.execute(
            select(plan_reminders.c.kind, plan_reminders.c.ends_on).where(
                plan_reminders.c.user_id == user_id
            )
        )
    return [OwedReminder(row.kind, row.ends_on) for row in rows]


def test_three_days_before_the_end_says_it_ends_soon() -> None:
    today = _plan("paid", date(2027, 3, 17), PAID_ENDS)
    owed = reminder_owed(today, None, MORNING)
    assert owed == OwedReminder(ReminderKind.ENDS_SOON, PAID_ENDS)


def test_four_days_before_the_end_says_nothing() -> None:
    assert reminder_owed(_plan("paid", date(2027, 3, 16), PAID_ENDS), None, MORNING) is None


def test_the_last_day_says_it_is_the_last_day() -> None:
    owed = reminder_owed(_plan("free_month", date(2027, 2, 28), date(2027, 2, 28)), None, MORNING)
    assert owed == OwedReminder(ReminderKind.LAST_DAY, date(2027, 2, 28))


def test_the_grace_says_nothing_more() -> None:
    assert reminder_owed(_plan("grace", date(2027, 3, 22), PAID_ENDS), None, MORNING) is None


def test_the_day_after_the_grace_says_gratis_has_begun() -> None:
    yesterday = _plan("grace", date(2027, 3, 23), PAID_ENDS)
    owed = reminder_owed(_plan("gratis", date(2027, 3, 24), None), yesterday, MORNING)
    assert owed == OwedReminder(ReminderKind.ON_GRATIS, PAID_ENDS)


def test_gratis_after_gratis_says_nothing() -> None:
    yesterday = _plan("gratis", date(2027, 3, 25), None)
    assert reminder_owed(_plan("gratis", date(2027, 3, 26), None), yesterday, MORNING) is None


def test_gratis_says_nothing_unless_yesterday_was_the_grace() -> None:
    # A paid period the admin took back leaves no grace: there is no plan end to tell.
    yesterday = _plan("paid", date(2027, 3, 23), date(2027, 3, 23))
    assert reminder_owed(_plan("gratis", date(2027, 3, 24), None), yesterday, MORNING) is None


def test_nothing_is_owed_before_eight_in_the_morning() -> None:
    today = _plan("paid", date(2027, 3, 20), PAID_ENDS)
    assert reminder_owed(today, None, time(7, 59)) is None


async def test_a_reminder_owed_is_written_once(databases: Databases) -> None:
    user_id = await _paying(databases)
    assert await _write(databases, _at(date(2027, 3, 17))) == 1
    assert await _write(databases, _at(date(2027, 3, 17), 15)) == 0
    assert await _written(databases, user_id) == [OwedReminder(ReminderKind.ENDS_SOON, PAID_ENDS)]


async def test_the_bell_gets_one_copy_of_each_reminder(databases: Databases) -> None:
    user_id = await _paying(databases)
    for hour in (9, 15):
        await _write(databases, _at(date(2027, 3, 17), hour))
    async with databases.owner.connect() as connection:
        rows = await connection.execute(
            select(person_notices.c.kind, person_notices.c.notice_values).where(
                person_notices.c.user_id == user_id
            )
        )
        copies = [(row.kind, row.notice_values) for row in rows]
    values = {
        "plan": "pribadi",
        "ends_on": "2027-03-20",
        "gratis_on": "2027-03-24",
        "frozen_on": "2027-03-24",
        "deleted_on": "2027-04-23",
    }
    assert copies == [("plan_ends_soon", values)]


async def test_the_morning_is_the_persons_own(databases: Databases) -> None:
    # 07:00 in Jakarta is midnight in UTC: still too early there.
    user_id = await _paying(databases)
    assert await _write(databases, _at(date(2027, 3, 20), 7)) == 0
    assert await _written(databases, user_id) == []


async def test_a_paid_renewal_moves_the_end_and_its_reminders(databases: Databases) -> None:
    user_id = await _paying(databases)
    await add_paid_period(databases, user_id, date(2027, 3, 21), date(2027, 4, 20))
    await _write(databases, _at(PAID_ENDS))
    assert await _written(databases, user_id) == []


async def test_a_renewal_waiting_for_the_admin_stops_the_reminders(databases: Databases) -> None:
    user_id = await _paying(databases)
    await ask_for_a_renewal(databases, user_id, RequestState.PROOF_SENT, ASKED_AT)
    await _write(databases, _at(PAID_ENDS))
    assert await _written(databases, user_id) == []


async def test_a_renewal_still_waiting_for_the_transfer_does_not(databases: Databases) -> None:
    user_id = await _paying(databases)
    await ask_for_a_renewal(
        databases, user_id, RequestState.WAITING_PAYMENT, _at(date(2027, 3, 18))
    )
    await _write(databases, _at(PAID_ENDS))
    assert await _written(databases, user_id) == [OwedReminder(ReminderKind.LAST_DAY, PAID_ENDS)]


async def test_the_free_month_ends_with_its_reminders(databases: Databases) -> None:
    user_id = await person_who_joined(databases, JOINED_BEFORE)
    await _write(databases, _at(date(2027, 2, 28)))
    assert await _written(databases, user_id) == [
        OwedReminder(ReminderKind.LAST_DAY, date(2027, 2, 28))
    ]


async def test_gratis_begins_with_a_reminder_after_the_grace(databases: Databases) -> None:
    user_id = await _paying(databases)
    await _write(databases, _at(date(2027, 3, 24)))
    assert await _written(databases, user_id) == [OwedReminder(ReminderKind.ON_GRATIS, PAID_ENDS)]


async def test_someone_frozen_is_not_reminded(databases: Databases) -> None:
    user_id = await _paying(databases)
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users).where(users.c.user_id == user_id).values(frozen_at=_at(PAID_ENDS, 1))
        )
    await _write(databases, _at(PAID_ENDS))
    assert await _written(databases, user_id) == []
