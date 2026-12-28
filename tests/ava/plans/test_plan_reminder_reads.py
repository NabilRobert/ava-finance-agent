"""Which written reminders each channel still owes (src/ava/plans/reminder_reads.py, D138):
the chats only the newest, on the day it was owed; the web the newest not closed for a week;
none once a renewal was paid or waits for the admin."""

import uuid
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import update

from ava.content.reminder_tables import plan_reminders
from ava.content.tables import users
from ava.metadata.vocabulary import ApprovalStatus
from ava.payments.vocabulary import RequestState
from ava.plans.reminder_kinds import ReminderKind
from ava.plans.reminder_reads import (
    DueReminder,
    due_telegram_reminders,
    mark_seen_on_web,
    mark_told_in_chat,
    owed_web_reminder,
    owed_whatsapp_reminder,
)

from ...conftest import Databases
from ...support.plans import add_paid_period, ask_for_a_renewal, person_who_joined

ENDS_ON = date(2027, 3, 20)
GRATIS_ON = date(2027, 3, 24)  # after the 3 days' grace
WIB = ZoneInfo("Asia/Jakarta")
TELEGRAM_ID = 555_001


def _at(day: date, hour: int = 9) -> datetime:
    return datetime(day.year, day.month, day.day, hour, tzinfo=WIB).astimezone(UTC)


NOW = _at(ENDS_ON, 10)


async def _person(databases: Databases, telegram_user_id: int | None = TELEGRAM_ID) -> uuid.UUID:
    user_id = await person_who_joined(databases, datetime(2027, 2, 10, tzinfo=UTC))
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users)
            .where(users.c.user_id == user_id)
            .values(telegram_user_id=telegram_user_id)
        )
    return user_id


async def _owed(
    databases: Databases, user_id: uuid.UUID, kind: ReminderKind, owed_at: datetime
) -> None:
    async with databases.app.begin() as connection:
        await connection.execute(
            plan_reminders.insert().values(
                user_id=user_id, kind=kind, ends_on=ENDS_ON, owed_at=owed_at
            )
        )


def _for(user_id: uuid.UUID, kind: ReminderKind = ReminderKind.LAST_DAY) -> DueReminder:
    return DueReminder(user_id, kind, ENDS_ON, GRATIS_ON)


async def _telegram(databases: Databases) -> list[DueReminder]:
    async with databases.app.connect() as connection:
        due = await due_telegram_reminders(connection, NOW)
    return [each.reminder for each in due]


async def _chat(databases: Databases, user_id: uuid.UUID) -> DueReminder | None:
    async with databases.app.connect() as connection:
        return await owed_whatsapp_reminder(connection, user_id, NOW)


async def _web(databases: Databases, user_id: uuid.UUID, now: datetime = NOW) -> DueReminder | None:
    async with databases.app.connect() as connection:
        return await owed_web_reminder(connection, user_id, now)


async def test_telegram_tells_the_newest_reminder_owed_today(databases: Databases) -> None:
    # Two owed the same day happen only when two ends meet; the later one is told.
    user_id = await _person(databases)
    await _owed(databases, user_id, ReminderKind.ENDS_SOON, _at(ENDS_ON, 8))
    await _owed(databases, user_id, ReminderKind.LAST_DAY, _at(ENDS_ON, 9))
    assert await _telegram(databases) == [_for(user_id)]


async def test_a_reminder_told_is_not_told_again(databases: Databases) -> None:
    user_id = await _person(databases)
    await _owed(databases, user_id, ReminderKind.LAST_DAY, _at(ENDS_ON))
    async with databases.app.begin() as connection:
        await mark_told_in_chat(connection, _for(user_id), NOW)
    assert await _telegram(databases) == []


async def test_a_reminder_from_yesterday_is_not_told_in_chat(databases: Databases) -> None:
    # The bot was down: "ends in 3 days" would be wrong today.
    user_id = await _person(databases)
    await _owed(databases, user_id, ReminderKind.ENDS_SOON, _at(date(2027, 3, 19), 23))
    assert await _telegram(databases) == []


async def test_whatsapp_only_people_are_told_with_their_next_reply(databases: Databases) -> None:
    user_id = await _person(databases, telegram_user_id=None)
    await _owed(databases, user_id, ReminderKind.LAST_DAY, _at(ENDS_ON))
    assert (await _telegram(databases), await _chat(databases, user_id)) == ([], _for(user_id))


async def test_someone_on_telegram_gets_no_second_reminder_on_whatsapp(
    databases: Databases,
) -> None:
    user_id = await _person(databases)
    await _owed(databases, user_id, ReminderKind.LAST_DAY, _at(ENDS_ON))
    assert await _chat(databases, user_id) is None


async def test_a_renewal_paid_since_takes_the_reminder_back(databases: Databases) -> None:
    user_id = await _person(databases)
    await _owed(databases, user_id, ReminderKind.LAST_DAY, _at(ENDS_ON))
    await add_paid_period(databases, user_id, date(2027, 3, 21), date(2027, 4, 20))
    assert (await _telegram(databases), await _web(databases, user_id)) == ([], None)


async def test_a_proof_sent_since_takes_the_reminder_back(databases: Databases) -> None:
    user_id = await _person(databases)
    await _owed(databases, user_id, ReminderKind.LAST_DAY, _at(ENDS_ON))
    await ask_for_a_renewal(databases, user_id, RequestState.PROOF_SENT, NOW)
    assert (await _telegram(databases), await _web(databases, user_id)) == ([], None)


async def test_someone_no_longer_let_in_is_told_nowhere(databases: Databases) -> None:
    user_id = await _person(databases)
    await _owed(databases, user_id, ReminderKind.LAST_DAY, _at(ENDS_ON))
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users)
            .where(users.c.user_id == user_id)
            .values(approval_status=ApprovalStatus.DECLINED)
        )
    assert (await _telegram(databases), await _web(databases, user_id)) == ([], None)


async def test_the_web_shows_the_newest_until_it_is_closed(databases: Databases) -> None:
    user_id = await _person(databases)
    await _owed(databases, user_id, ReminderKind.ENDS_SOON, _at(date(2027, 3, 17)))
    await _owed(databases, user_id, ReminderKind.LAST_DAY, _at(ENDS_ON))
    shown = await _web(databases, user_id, NOW + timedelta(days=2))
    async with databases.app.begin() as connection:
        await mark_seen_on_web(connection, _for(user_id), NOW)
    assert (shown, await _web(databases, user_id)) == (_for(user_id), None)


async def test_the_web_stops_showing_it_after_a_week(databases: Databases) -> None:
    user_id = await _person(databases)
    await _owed(databases, user_id, ReminderKind.LAST_DAY, _at(ENDS_ON))
    assert await _web(databases, user_id, _at(ENDS_ON) + timedelta(days=8)) is None
