"""What Ava answers about people, as the front ends read it, and the person a front end
holds once it knows them (`Person`).

Each TypedDict mirrors the Pydantic response model of the same name without `Response`
(src/ava/api/people_models.py), so a front end knows the fields without importing Ava.
"""

from dataclasses import dataclass
from typing import Literal, NotRequired, TypedDict


@dataclass(frozen=True)
class Person:
    user_id: str | None  # None until they accept the agreement: nothing is kept (D35)
    status: str  # unregistered, pending, approved or declined (D23, D35)
    is_new: bool
    needs_agreement: bool  # they haven't accepted the newest version that needs it
    needs_setup: bool = False  # approved, and the first setup not yet answered (D43)
    chosen_language: str | None = None  # picked in the setup; wins over Telegram's


@dataclass(frozen=True)
class Accepting:
    """The person just tapped Accept on this version of the agreement, here (D35)."""

    version: int
    channel: str = "bot"  # or "web"


class TelegramPersonJson(TypedDict):
    """Who a Telegram account is (POST /v1/people/telegram). The setup fields come only
    for someone registered."""

    user_id: str | None  # None: blocked, or not registered until they accept
    status: str  # approved, pending, declined, or unregistered
    is_new: bool
    needs_agreement: bool
    needs_setup: NotRequired[bool]
    chosen_language: NotRequired[str | None]  # None: no language chosen in the setup


class AgreementJson(TypedDict):
    """The current agreement's version and text, in one language."""

    version: int
    language: str  # id, en or ja
    text: str


class JoinJson(TypedDict):
    """What came of opening an invite link."""

    status: Literal["requested", "already_member", "invalid_invite", "unknown_user", "invites_off"]
    is_new: bool  # a request was made just now: the moment to tell the owner
    business_id: str | None  # set with a new request, for the owner's notice
    business_name: str | None
    owner_telegram_id: int | None  # None also when the owner has no Telegram
    owner_language: str | None


class DeletionRequestedJson(TypedDict):
    """The person's data goes after the grace period, unless they undo it."""

    status: Literal["pending"]
    delete_after: str


class SummarySettingsJson(TypedDict):
    """Whether the person gets the daily summary, and when."""

    is_enabled: bool
    at: str  # "21:30"


class CurrencyTotalJson(TypedDict):
    """One currency's sums for the day, never mixed with another's (D39)."""

    currency: str
    spent_minor: int
    income_minor: int


class TopSpendingJson(TypedDict):
    """One of the day's biggest spending categories, in one currency."""

    category: str
    currency: str
    amount_minor: int


class DaySummaryJson(TypedDict):
    """A day's summary: each due one for the bot, or the first message's on WhatsApp."""

    user_id: str
    telegram_user_id: int | None  # None for someone on WhatsApp alone (W6)
    language: str | None  # None: no language known; the front end uses English
    day: str  # "2026-12-06"
    is_today: bool  # a time from noon on: the day so far
    entry_count: int
    totals: list[CurrencyTotalJson]
    top_spending: list[TopSpendingJson]
