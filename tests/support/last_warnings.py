"""The last warning before a deletion (D160) on any day of 2027: Yosan writes what is owed,
Telegram reads and tells it, the email goes. Made-up people in a throwaway database."""

import uuid
from datetime import date

from sqlalchemy import select

from ava.api.plan_reminders import PlanReminderJson, keep_reminder_told, owed_on_telegram
from ava.bell.kinds import NoticeKind
from ava.content.bell_tables import person_notices
from ava.content.unpaid_tables import deletion_days_told
from ava.plans.last_warning import write_last_warnings
from ava.plans.plan_emails import send_plan_emails
from ava.signin.email_sender import FakeEmailSender

from ..conftest import Databases
from .unpaid import STARTS_ON, noon


class LastWarnings:
    """One person's last warnings, on every channel."""

    def __init__(self, databases: Databases, user_id: uuid.UUID) -> None:
        self.databases = databases
        self.user_id = user_id

    async def write(self, day: date, *, is_deletion_on: bool = True) -> int:
        """Yosan's round at noon; how many new warnings are owed."""
        async with self.databases.app.begin() as connection:
            return await write_last_warnings(
                connection, noon(day), STARTS_ON, is_deletion_on=is_deletion_on
            )

    async def read_on_telegram(self, day: date) -> PlanReminderJson | None:
        """What the bot is given to send them that day; None: nothing."""
        async with self.databases.app.connect() as connection:
            owed = await owed_on_telegram(connection, noon(day), STARTS_ON)
        theirs = [each.reminder for each in owed if each.user_id == str(self.user_id)]
        return theirs[0] if theirs else None

    async def told_on_telegram(self, day: date, reminder: PlanReminderJson) -> None:
        async with self.databases.app.begin() as connection:
            await keep_reminder_told(connection, self.user_id, reminder, noon(day))

    async def reach_telegram(self, day: date) -> date | None:
        """The whole way on one day; the deletion day they heard, None when nothing was owed."""
        await self.write(day)
        reminder = await self.read_on_telegram(day)
        if reminder is None:
            return None
        await self.told_on_telegram(day, reminder)
        return reminder.deleted_on

    async def email(self, day: date, sender: FakeEmailSender) -> None:
        await send_plan_emails(self.databases.app, sender, STARTS_ON, noon(day))

    async def days_told(self) -> list[date]:
        """The days that reached them in a last warning."""
        told = deletion_days_told.c
        query = select(told.named_day).where(
            told.user_id == self.user_id, told.last_warning_at.is_not(None)
        )
        async with self.databases.owner.connect() as connection:
            return list(await connection.scalars(query.order_by(told.named_day)))

    async def days_in_the_bell(self) -> list[object]:
        bell = person_notices.c
        query = select(bell.notice_values).where(
            bell.user_id == self.user_id, bell.kind == NoticeKind.PLAN_DELETION_SOON.value
        )
        async with self.databases.owner.connect() as connection:
            return [values["deleted_on"] for values in await connection.scalars(query)]
