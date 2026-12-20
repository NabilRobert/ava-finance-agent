"""The shapes of the person routes' answers: who a Telegram account is, the agreement,
businesses and joiners, deletion, and the daily summary.

Each is the route's `response_model`, so FastAPI documents it; one sent as a JSONResponse
is built from its model (`model_dump(mode="json")`). ava_client mirrors the ones the front
ends read as TypedDicts of the same name (ava_client/people.py).
"""

from typing import Literal

from ava.api.draft_models import ResponseModel


class CurrencyTotalResponse(ResponseModel):
    """One currency's sums for the day, never mixed with another's (D39)."""

    currency: str
    spent_minor: int
    income_minor: int


class TopSpendingResponse(ResponseModel):
    """One of the day's biggest spending categories, in one currency."""

    category: str
    currency: str
    amount_minor: int


class DaySummaryResponse(ResponseModel):
    """One person's day in numbers (D42)."""

    user_id: str
    telegram_user_id: int | None  # None for someone on WhatsApp alone (W6)
    language: str | None  # None: no language known; the front end uses English
    day: str  # "2026-12-06"
    is_today: bool  # a time from noon on: the day so far
    entry_count: int
    totals: list[CurrencyTotalResponse]
    top_spending: list[TopSpendingResponse]


class DueSummariesResponse(ResponseModel):
    """Every daily summary whose time has come, a page at a time."""

    summaries: list[DaySummaryResponse]


class SummarySentResponse(ResponseModel):
    """The bot sent the day's summary: it isn't sent again that day."""

    status: Literal["sent"]


class SummarySettingsResponse(ResponseModel):
    """Whether the person gets the daily summary, and when."""

    is_enabled: bool
    at: str  # "21:30"
