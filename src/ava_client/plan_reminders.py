"""The plan reminders through Yosan's API (D138): Telegram's that are due, and marking one
told. Each `…Json` mirrors the Pydantic model of the same name in `ava/api/plan_reminders.py`.
WhatsApp's comes with its notices (whatsapp_notices.py), and the web's with GET /v1/plan.
"""

from typing import Literal, TypedDict

from ava_client import AvaClient

type ReminderKindName = Literal[
    "ends_soon",
    "last_day",
    "on_gratis",
    "extra_day",
    "last_extra_day",
    "before_deletion",
    "plan_started",
    "active_again",
]


class PlanReminderJson(TypedDict):
    kind: ReminderKindName
    ends_on: str  # ISO date: the plan's last day, on the person's clock
    gratis_on: str  # ISO date: the first day on Gratis, after the grace (goes with D160)
    frozen_on: str  # ISO date: the first day frozen for not paying (D160)
    # ISO date: the day the account and its data are deleted (D160). None only for a kind whose
    # words don't name it (a plan began, or opened again).
    deleted_on: str | None
    turned_down_at: str | None  # ISO time, sent back as it came; None: no payment turned down
    is_free_month_used: bool  # D160: the end is a free month cut short; one was used before


class TelegramPlanReminderResponse(TypedDict):
    user_id: str
    telegram_user_id: int
    language: str | None  # Telegram's language for them; None when it never said
    reminder: PlanReminderJson


class PlanReminders:
    def __init__(self, client: AvaClient) -> None:
        self._client = client

    async def due_on_telegram(self) -> list[TelegramPlanReminderResponse]:
        """The newest reminder owed today to each person on Telegram; raises on a failure."""
        response = await self._client.call("GET", "/v1/plan-reminders/telegram")
        response.raise_for_status()
        return response.json()

    async def told(self, user_id: str, reminder: PlanReminderJson, *, is_delivered: bool) -> None:
        """Done with this one: it was delivered, or Telegram can never reach the person."""
        body = {"user_id": user_id, "reminder": reminder, "is_delivered": is_delivered}
        response = await self._client.call("POST", "/v1/plan-reminders/told", body=body)
        response.raise_for_status()
