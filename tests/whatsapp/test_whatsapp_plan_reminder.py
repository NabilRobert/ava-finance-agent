"""A WhatsApp-only person hears their plan is ending with their next reply (D138): once, and
never when they have Telegram, where the bot told them already. The words are Telegram's, but
the way on is in the chat (D148)."""

import uuid
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from ava.content.reminder_tables import plan_reminders
from ava.plans.reminder_kinds import ReminderKind
from ava_client.plan_reminders import PlanReminderJson
from bot.ending_lines import ending_text
from whatsapp.plan_sign_up_lines import sign_up_here

from ..conftest import Databases
from ..support.plans import JAKARTA, add_paid_period, move_join_day
from ..support.whatsapp_people import connected_person
from ..support.whatsapp_talk import talk

PAST_THE_FREE_MONTH = datetime(2026, 10, 2, tzinfo=UTC)  # its free month ended 1 November


async def _owed_today(databases: Databases, user_id: uuid.UUID) -> str:
    """Their paid month ends today and its reminder is owed now; what WhatsApp should say."""
    now = datetime.now(UTC)
    today = now.astimezone(ZoneInfo(JAKARTA)).date()
    await move_join_day(databases, user_id, PAST_THE_FREE_MONTH)
    await add_paid_period(databases, user_id, today - timedelta(days=29), today)
    async with databases.app.begin() as connection:
        await connection.execute(
            plan_reminders.insert().values(
                user_id=user_id,
                kind=ReminderKind.LAST_DAY,
                ends_on=today,
                owed_at=now,
                owed_on=today,
            )
        )
    frozen_on = (today + timedelta(days=4)).isoformat()
    reminder: PlanReminderJson = {
        "kind": "last_day",
        "ends_on": today.isoformat(),
        "gratis_on": frozen_on,
        "frozen_on": frozen_on,
        "deleted_on": (today + timedelta(days=34)).isoformat(),
        "is_free_month_used": False,
    }
    said = ending_text(reminder, "id", "web", sign_up_here("id"))
    assert "kirim “perpanjang”" in said
    return said


async def test_the_next_reply_tells_the_reminder_once(databases: Databases) -> None:
    user_id, lid = await connected_person(databases.app, telegram_user_id=None)
    said = await _owed_today(databases, user_id)
    async with talk(databases.app, is_paying=True) as chat:
        first, second = await chat.say(lid, "bantuan"), await chat.say(lid, "bantuan")
    assert (said in first, said in second) == (True, False)


async def test_someone_on_telegram_hears_it_there_not_here(databases: Databases) -> None:
    user_id, lid = await connected_person(databases.app)
    said = await _owed_today(databases, user_id)
    async with talk(databases.app, is_paying=True) as chat:
        replies = await chat.say(lid, "bantuan")
    assert said not in replies
