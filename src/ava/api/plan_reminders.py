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
from ava.plans.reminder_kinds import ReminderKind
from ava.plans.reminder_reads import (
    DueReminder,
    due_telegram_reminders,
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
    # D160: the first day frozen for not paying, and the day it and its data are deleted,
    # if nothing more is paid. Every reminder names both.
    frozen_on: date
    deleted_on: date
    # D160: the end is a free month cut short, as these identifiers had one before; the
    # extra days then begin at once.
    is_free_month_used: bool = False
    # The first day of the paid period ending then, so "active again" can say the days run
    # from it to the end (D160); None for a free month's end.
    first_day: date | None = None

    @classmethod
    def of(cls, reminder: DueReminder) -> Self:
        unpaid = unpaid_dates(reminder.ends_on)
        return cls(
            kind=reminder.kind,
            ends_on=reminder.ends_on,
            frozen_on=unpaid.frozen_on,
            deleted_on=unpaid.deleted_on,
            is_free_month_used=reminder.is_free_month_used,
            first_day=reminder.first_day,
        )

    def reminder_of(self, user_id: uuid.UUID) -> DueReminder:
        return DueReminder(
            user_id, self.kind, self.ends_on, self.is_free_month_used, self.first_day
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
        return DueReminder(self.user_id, self.kind, self.ends_on)


class ReminderMarkedResponse(BaseModel):
    status: Literal["told", "seen"]


@router.get("/v1/plan-reminders/telegram")
async def telegram_reminders(request: Request) -> list[TelegramPlanReminderResponse]:
    async with state_of(request).engine.connect() as connection:
        due = await due_telegram_reminders(connection, datetime.now(UTC))
    return [
        TelegramPlanReminderResponse(
            user_id=str(each.reminder.user_id),
            telegram_user_id=each.telegram_user_id,
            language=each.language,
            reminder=PlanReminderJson.of(each.reminder),
        )
        for each in due
    ]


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
