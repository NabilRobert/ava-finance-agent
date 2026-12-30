"""The plan reminders' routes (D137, D138). The bot and the web back end call them; people
never do.

GET  /v1/plan-reminders/telegram   the newest reminder owed today to each person on Telegram
POST /v1/plan-reminders/told       the chat told it (Telegram's send went, or it was gone)
POST /v1/plan/reminder-seen        the person closed the web's pop-up (GET /v1/plan shows it)

WhatsApp gets its reminder with the next reply, through the WhatsApp notices
(api/whatsapp_notices.py), and marks it told there.
"""

import uuid
from datetime import UTC, date, datetime
from typing import Literal, Self

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from ava.api.shared import CallerKey, plans_start_of, refusal_of, state_of
from ava.plans.named_days import NamedDays, named_days_of
from ava.plans.reminder_kinds import PLAN_STARTS, ReminderKind
from ava.plans.reminder_reads import (
    DueReminder,
    due_telegram_reminders,
    gratis_on,
    mark_seen_on_web,
    mark_told_in_chat,
)
from ava.plans.unpaid import unpaid_dates
from ava.request.gates import Admission

router = APIRouter()


class PlanReminderJson(BaseModel):
    """What one reminder says; each channel writes it in its own words."""

    kind: ReminderKind
    ends_on: date  # the plan's last day, on the person's clock
    gratis_on: date  # the first day on Gratis, after the 3 days' grace (goes with D160)
    # D160: the first day frozen for not paying, if nothing more is paid.
    frozen_on: date
    # The day the account and its data are then deleted, as named_days.py gives it. None only
    # for a plan that began or opened again, whose words don't name it.
    deleted_on: date | None
    # D160: the end is a free month cut short, as these identifiers had one before; the
    # extra days then begin at once.
    is_free_month_used: bool = False

    @classmethod
    def of(cls, reminder: DueReminder, days: NamedDays | None) -> Self | None:
        """`days` are the person's now; None: they have none (a test user, plans off). None
        for a reminder whose words name the deletion day while there is none to name."""
        deleted_on = None if days is None else days.deleted_on
        if deleted_on is None and reminder.kind not in PLAN_STARTS:
            return None
        return cls(
            kind=reminder.kind,
            ends_on=reminder.ends_on,
            gratis_on=reminder.gratis_on,
            frozen_on=unpaid_dates(reminder.ends_on).frozen_on,
            deleted_on=deleted_on,
            is_free_month_used=reminder.is_free_month_used,
        )

    def reminder_of(self, user_id: uuid.UUID) -> DueReminder:
        return DueReminder(
            user_id, self.kind, self.ends_on, self.gratis_on, self.is_free_month_used
        )


class TelegramPlanReminderResponse(BaseModel):
    user_id: str
    telegram_user_id: int
    language: str | None  # Telegram's language for them; None when it never said
    reminder: PlanReminderJson


class ReminderBody(BaseModel):
    """Which reminder was told or closed, as it was read."""

    user_id: uuid.UUID
    kind: ReminderKind
    ends_on: date

    def reminder(self) -> DueReminder:
        return DueReminder(self.user_id, self.kind, self.ends_on, gratis_on(self.ends_on))


class ReminderMarkedResponse(BaseModel):
    status: Literal["told", "seen"]


@router.get("/v1/plan-reminders/telegram")
async def telegram_reminders(request: Request) -> list[TelegramPlanReminderResponse]:
    now, starts_on = datetime.now(UTC), plans_start_of(request)
    owed: list[TelegramPlanReminderResponse] = []
    async with state_of(request).engine.connect() as connection:
        for each in await due_telegram_reminders(connection, now):
            user_id = each.reminder.user_id
            days = await named_days_of(connection, user_id, now, starts_on)
            reminder = PlanReminderJson.of(each.reminder, days)
            if reminder is None:
                continue
            owed.append(
                TelegramPlanReminderResponse(
                    user_id=str(user_id),
                    telegram_user_id=each.telegram_user_id,
                    language=each.language,
                    reminder=reminder,
                )
            )
    return owed


@router.post("/v1/plan-reminders/told")
async def reminder_told(request: Request, body: ReminderBody) -> ReminderMarkedResponse:
    async with state_of(request).engine.begin() as connection:
        await mark_told_in_chat(connection, body.reminder(), datetime.now(UTC))
    return ReminderMarkedResponse(status="told")


@router.post("/v1/plan/reminder-seen", response_model=ReminderMarkedResponse)
async def reminder_seen(
    request: Request, body: ReminderBody, caller_key: CallerKey = None
) -> ReminderMarkedResponse | JSONResponse:
    async with state_of(request).engine.begin() as connection:
        admission = Admission(caller_key, None, body.user_id, None)
        # "correct", not "record": a frozen person must be able to close the pop-up (bug 272).
        refusal = await refusal_of(
            connection, admission, "correct", starts_on=plans_start_of(request)
        )
        if refusal is not None:
            return refusal
        await mark_seen_on_web(connection, body.reminder(), datetime.now(UTC))
    return ReminderMarkedResponse(status="seen")
