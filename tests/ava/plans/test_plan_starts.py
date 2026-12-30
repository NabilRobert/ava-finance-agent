"""The plan-start notices (src/ava/plans/plan_starts.py, D160): a paid plan that begins says so,
and a frozen account an approval opens says it is active again, at once and with no code; a
code sent after that still brings the days to today. Paid days that carry on say nothing."""

import uuid
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import delete, select, update

from ava.bell.kinds import NoticeKind
from ava.content.bell_tables import person_notices
from ava.content.payment_tables import payment_requests
from ava.content.plan_tables import paid_periods
from ava.content.reminder_tables import plan_reminders
from ava.payments.activation import activate
from ava.payments.decisions import approve, undo
from ava.payments.vocabulary import RequestState
from ava.plans.plan_on import plan_on
from ava.plans.plan_starts import write_plan_starts
from ava.plans.reminder_kinds import ReminderKind
from ava.plans.reminder_loop import write_reminders_now
from ava.plans.reminder_reads import owed_web_reminder

from ...conftest import Databases
from ...support.plans import add_paid_period, ask_for_a_renewal, person_who_joined

STARTS_ON = date(2027, 2, 1)
JOINED_BEFORE = datetime(2027, 1, 10, tzinfo=UTC)  # free to 28 February, frozen from 4 March
WIB = ZoneInfo("Asia/Jakarta")


def _at(day: date, hour: int = 9) -> datetime:
    return datetime(day.year, day.month, day.day, hour, tzinfo=WIB).astimezone(UTC)


async def _told(databases: Databases, user_id: uuid.UUID) -> list[tuple[ReminderKind, date]]:
    async with databases.app.connect() as connection:
        rows = await connection.execute(
            select(plan_reminders.c.kind, plan_reminders.c.ends_on).where(
                plan_reminders.c.user_id == user_id,
                plan_reminders.c.kind.in_((ReminderKind.PLAN_STARTED, ReminderKind.ACTIVE_AGAIN)),
            )
        )
    return [(row.kind, row.ends_on) for row in rows]


async def _loop(databases: Databases, now: datetime) -> int:
    async with databases.app.begin() as connection:
        return await write_plan_starts(connection, now, STARTS_ON)


async def _approved(
    databases: Databases,
    user_id: uuid.UUID,
    now: datetime,
    proof_sent_at: datetime | None = None,  # None: approved with no proof
) -> uuid.UUID:
    """The newest request's id, approved."""
    await ask_for_a_renewal(databases, user_id, RequestState.PROOF_SENT, now)
    async with databases.owner.begin() as connection:
        request_id = await connection.scalar(
            select(payment_requests.c.request_id)
            .where(payment_requests.c.user_id == user_id)
            .order_by(payment_requests.c.created_at.desc())
            .limit(1)
        )
        assert request_id is not None
        await connection.execute(
            update(payment_requests)
            .where(payment_requests.c.request_id == request_id)
            .values(proof_sent_at=proof_sent_at)
        )
    async with databases.app.begin() as connection:
        await approve(connection, request_id, now, STARTS_ON)
    return request_id


async def test_a_paid_plan_after_the_free_month_says_it_began(databases: Databases) -> None:
    user_id = await person_who_joined(databases, JOINED_BEFORE)
    await add_paid_period(databases, user_id, date(2027, 3, 1), date(2027, 3, 31))
    assert await _loop(databases, _at(date(2027, 3, 1))) == 1
    assert await _told(databases, user_id) == [(ReminderKind.PLAN_STARTED, date(2027, 3, 31))]


async def test_nothing_is_said_before_eight_in_the_morning(databases: Databases) -> None:
    user_id = await person_who_joined(databases, JOINED_BEFORE)
    await add_paid_period(databases, user_id, date(2027, 3, 1), date(2027, 3, 31))
    await _loop(databases, _at(date(2027, 3, 1), 7))
    assert await _told(databases, user_id) == []


async def test_paid_days_that_carry_on_say_nothing(databases: Databases) -> None:
    user_id = await person_who_joined(databases, JOINED_BEFORE)
    await add_paid_period(databases, user_id, date(2027, 3, 1), date(2027, 3, 31))
    await add_paid_period(databases, user_id, date(2027, 4, 1), date(2027, 4, 30))
    await _loop(databases, _at(date(2027, 4, 1)))
    assert await _told(databases, user_id) == []


async def test_an_approval_opens_a_frozen_account_at_once(databases: Databases) -> None:
    """Its days begin by themselves 3 days on, or with the code; the freeze lifts now."""
    user_id = await person_who_joined(databases, JOINED_BEFORE)
    late_at_night = _at(date(2027, 3, 10), 23)
    await _approved(databases, user_id, late_at_night)
    async with databases.app.connect() as connection:
        today = await plan_on(connection, user_id, late_at_night, STARTS_ON)
    assert today is not None and today.payment_waiting == "start"
    assert await _told(databases, user_id) == [(ReminderKind.ACTIVE_AGAIN, date(2027, 4, 12))]


async def test_the_opened_account_is_told_from_when_to_when_its_paid_days_run(
    databases: Databases,
) -> None:
    """The bell, the chats and the email name both days, and no code (D160)."""
    user_id = await person_who_joined(databases, JOINED_BEFORE)
    approved_at = _at(date(2027, 3, 10), 23)
    await _approved(databases, user_id, approved_at)
    async with databases.app.connect() as connection:
        shown = await owed_web_reminder(connection, user_id, approved_at)
        values = await connection.scalar(
            select(person_notices.c.notice_values).where(
                person_notices.c.user_id == user_id,
                person_notices.c.kind == NoticeKind.PLAN_ACTIVE_AGAIN,
            )
        )
    assert shown is not None and shown.first_day == date(2027, 3, 13)
    assert values is not None
    assert (values["first_day"], values["ends_on"]) == ("2027-03-13", "2027-04-12")


async def test_a_proof_sent_in_the_extra_days_says_the_plan_began_not_open_again(
    databases: Databases,
) -> None:
    """Bug 280: the proof held the freeze off, so nothing was ever frozen to open again."""
    user_id = await person_who_joined(databases, JOINED_BEFORE)
    sent_at = _at(date(2027, 3, 2))  # in the extra days, before the freeze on 4 March
    await _approved(databases, user_id, _at(date(2027, 3, 10)), proof_sent_at=sent_at)
    assert await _told(databases, user_id) == []  # not "open again" at the approval
    assert await _loop(databases, _at(date(2027, 3, 13))) == 1
    assert await _told(databases, user_id) == [(ReminderKind.PLAN_STARTED, date(2027, 4, 12))]


async def test_a_proof_sent_on_the_first_frozen_day_opens_it_again(databases: Databases) -> None:
    user_id = await person_who_joined(databases, JOINED_BEFORE)
    sent_at = _at(date(2027, 3, 4), 0)  # just after midnight in Jakarta: frozen already
    await _approved(databases, user_id, _at(date(2027, 3, 10)), proof_sent_at=sent_at)
    assert await _told(databases, user_id) == [(ReminderKind.ACTIVE_AGAIN, date(2027, 4, 12))]


async def test_the_days_beginning_later_say_nothing_more(databases: Databases) -> None:
    user_id = await person_who_joined(databases, JOINED_BEFORE)
    await _approved(databases, user_id, _at(date(2027, 3, 10)))
    await _loop(databases, _at(date(2027, 3, 13)))
    assert await _told(databases, user_id) == [(ReminderKind.ACTIVE_AGAIN, date(2027, 4, 12))]


async def test_an_approval_in_the_extra_days_says_the_plan_began(databases: Databases) -> None:
    user_id = await person_who_joined(databases, JOINED_BEFORE)
    await _approved(databases, user_id, _at(date(2027, 3, 2)))
    assert await _told(databases, user_id) == [(ReminderKind.PLAN_STARTED, date(2027, 4, 1))]


async def test_the_code_after_that_brings_the_days_to_today(databases: Databases) -> None:
    user_id = await person_who_joined(databases, JOINED_BEFORE)
    now = _at(date(2027, 3, 10))
    await _approved(databases, user_id, now)
    async with databases.owner.connect() as connection:
        code = await connection.scalar(
            select(payment_requests.c.code).where(payment_requests.c.user_id == user_id)
        )
    async with databases.app.begin() as connection:
        answer = await activate(connection, user_id, code, now, STARTS_ON)
    assert (answer.status, answer.active_until) == ("active", date(2027, 4, 9))
    # One notice, with the days the code gave: the approval's own (12 April) went (bug 275).
    assert await _told(databases, user_id) == [(ReminderKind.ACTIVE_AGAIN, date(2027, 4, 9))]


async def test_an_undone_approval_no_longer_says_the_account_is_open(
    databases: Databases,
) -> None:
    """Bug 275: nowhere still says active until a day that no longer holds; approved again
    with the same last day, it is told again."""
    user_id = await person_who_joined(databases, JOINED_BEFORE)
    now = _at(date(2027, 3, 10))
    request_id = await _approved(databases, user_id, now)
    async with databases.app.begin() as connection:
        await undo(connection, request_id, now, STARTS_ON)
    async with databases.app.connect() as connection:
        on_the_web = await owed_web_reminder(connection, user_id, now)
    assert (on_the_web, await _told(databases, user_id)) == (None, [])
    await _approved(databases, user_id, now)
    async with databases.app.connect() as connection:
        on_the_web = await owed_web_reminder(connection, user_id, now)
    assert on_the_web is not None and on_the_web.kind == ReminderKind.ACTIVE_AGAIN


async def test_a_plan_start_whose_days_are_gone_is_not_shown(databases: Databases) -> None:
    user_id = await person_who_joined(databases, JOINED_BEFORE)
    now = _at(date(2027, 3, 10))
    await _approved(databases, user_id, now)
    async with databases.owner.begin() as connection:
        await connection.execute(delete(paid_periods).where(paid_periods.c.user_id == user_id))
    async with databases.app.connect() as connection:
        assert await owed_web_reminder(connection, user_id, now) is None


async def test_avas_loop_writes_a_plan_start(databases: Databases) -> None:
    user_id = await person_who_joined(databases, JOINED_BEFORE)
    await add_paid_period(databases, user_id, date(2027, 3, 1), date(2027, 3, 31))
    await write_reminders_now(databases.app, STARTS_ON, _at(date(2027, 3, 1)))
    assert await _told(databases, user_id) == [(ReminderKind.PLAN_STARTED, date(2027, 3, 31))]
