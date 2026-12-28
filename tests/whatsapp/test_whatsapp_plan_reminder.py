"""A WhatsApp-only person hears their plan is ending with their next reply (D138): once, in
Telegram's words, and never when they have Telegram, where the bot told them already."""

import uuid
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from ava.content.reminder_tables import plan_reminders
from ava.plans.reminder_kinds import ReminderKind
from bot.ending_lines import ending_text

from ..conftest import Databases
from ..support.plans import JAKARTA
from ..support.whatsapp_people import connected_person
from ..support.whatsapp_talk import talk


async def _owed_today(databases: Databases, user_id: uuid.UUID) -> str:
    """Their last-day reminder, owed now; what WhatsApp should say."""
    now = datetime.now(UTC)
    today = now.astimezone(ZoneInfo(JAKARTA)).date()
    async with databases.app.begin() as connection:
        await connection.execute(
            plan_reminders.insert().values(
                user_id=user_id, kind=ReminderKind.LAST_DAY, ends_on=today, owed_at=now
            )
        )
    gratis_on = (today + timedelta(days=4)).isoformat()
    return ending_text("last_day", today.isoformat(), gratis_on, "id", "web")


async def test_the_next_reply_tells_the_reminder_once(databases: Databases) -> None:
    user_id, lid = await connected_person(databases.app, telegram_user_id=None)
    said = await _owed_today(databases, user_id)
    async with talk(databases.app) as chat:
        first, second = await chat.say(lid, "bantuan"), await chat.say(lid, "bantuan")
    assert (said in first, said in second) == (True, False)


async def test_someone_on_telegram_hears_it_there_not_here(databases: Databases) -> None:
    user_id, lid = await connected_person(databases.app)
    said = await _owed_today(databases, user_id)
    async with talk(databases.app) as chat:
        replies = await chat.say(lid, "bantuan")
    assert said not in replies
