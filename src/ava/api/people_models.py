"""The shapes of the person routes' answers: who a Telegram account is, the agreement,
businesses and joiners, deletion, and the daily summary.

Each is the route's `response_model`, so FastAPI documents it; one sent as a JSONResponse
is built from its model (`model_dump(mode="json")`). ava_client mirrors the ones the front
ends read as TypedDicts of the same name (ava_client/people.py).
"""

import uuid
from datetime import date, datetime
from typing import Literal

from ava.agreement import Language
from ava.api.draft_models import ResponseModel
from ava.plans.free_month_again import AccountOutcome


class TelegramPersonResponse(ResponseModel):
    """Who a Telegram account is in Ava, and what they still owe (POST /v1/people/telegram).

    Someone blocked or not yet registered gets the first four fields alone: the route
    leaves out what isn't set (`response_model_exclude_unset`)."""

    user_id: str | None  # None: not registered, blocked or waiting for their acceptance
    status: str  # approved, pending, declined, or unregistered (not accepted yet)
    is_new: bool  # registered just now: the front end tells the admin
    needs_agreement: bool  # owes an acceptance of the current version
    needs_setup: bool | None = None  # approved, and hasn't been through the setup yet
    chosen_language: str | None = None  # a language chosen in the setup; None: none chosen


class FoundPersonResponse(ResponseModel):
    """A registered Telegram account, as the web checks it on every visit."""

    user_id: str
    status: str  # approved, pending or declined
    display_name: str | None  # None once declined: a declined person keeps no name
    username: str | None  # None when the account has no Telegram username
    needs_agreement: bool
    needs_setup: bool
    chosen_language: str | None  # None: no language chosen in the setup
    is_frozen: bool  # the admin froze the account at their request (D102): the web's banner
    yosan_username: str | None  # their username in Yosan (D144); None: not set yet
    needs_username: bool  # let in, not frozen, and no username yet: the web asks first


class AgreementResponse(ResponseModel):
    """The current agreement's version and text, in one language."""

    version: int
    language: Language
    text: str


class AgreementAcceptedResponse(ResponseModel):
    """The person accepted the current version."""

    user_id: str
    needs_agreement: bool  # always false: they just accepted


class NewBusinessResponse(ResponseModel):
    """A new business, the admin's, approved as it is made (D105)."""

    business_id: str
    business_status: Literal["approved"]


class BusinessResponse(ResponseModel):
    """One business a person belongs to, with their role and standing in it."""

    business_id: str
    name: str
    role: str  # owner or member
    business_status: str  # pending, approved or declined: the admin's decision
    membership_status: str  # pending, approved or declined: the owner's decision
    # Whether the owner can invite people: false in a business made since plans started (D131).
    invites_open: bool


class BusinessesResponse(ResponseModel):
    """The businesses a person belongs to, by name."""

    businesses: list[BusinessResponse]


class InviteResponse(ResponseModel):
    """An owner's invite link token."""

    token: str


class JoinResponse(ResponseModel):
    """What came of opening an invite link; the HTTP status says it too (404 for the last
    two)."""

    status: Literal["requested", "already_member", "invalid_invite", "unknown_user", "invites_off"]
    is_new: bool  # a request was made just now: the moment to tell the owner
    business_id: str | None  # set with a new request, for the owner's notice
    business_name: str | None
    owner_telegram_id: int | None  # None also when the owner has no Telegram
    owner_language: str | None


class JoinRequestResponse(ResponseModel):
    """Someone who asked to join a business."""

    user_id: str
    display_name: str | None
    username: str | None  # None when they have no Telegram username
    requested_at: str


class JoinRequestsResponse(ResponseModel):
    """Who waits to join a business, oldest first."""

    join_requests: list[JoinRequestResponse]


class DecidedResponse(ResponseModel):
    """The owner's or the admin's decision is kept."""

    status: Literal["decided"]


class PendingBusinessResponse(ResponseModel):
    """A new business waiting for the admin."""

    business_id: uuid.UUID
    name: str
    requested_at: datetime


class PendingBusinessesResponse(ResponseModel):
    """Every business waiting for the admin."""

    businesses: list[PendingBusinessResponse]


class CountResponse(ResponseModel):
    """How many: accounts opened lately, or entries on the blocked list."""

    count: int


class RemovedResponse(ResponseModel):
    """How many blocked-list entries the typed id matched and removed."""

    removed: int


class FreeMonthGivenResponse(ResponseModel):
    """What taking a typed id off the free-month list did (plans/free_month_again.py)."""

    removed: int
    account: AccountOutcome  # "changed": an account's cut free month is a full one again
    # The account's free month as it is now. None: no account, plans have not started, or a
    # test user.
    free_month_ends_on: date | None
    is_free_month_over: bool  # that day has passed for the person


class DeletionRequestedResponse(ResponseModel):
    """The owner's data will be deleted after the grace period, unless it's undone."""

    status: Literal["pending"]
    delete_after: str


class PendingDeletionResponse(ResponseModel):
    """When a pending deletion happens, and what it would leave behind."""

    delete_after: str | None  # None: no deletion is pending
    # An approved payment leaves its record for ten years (D145): the question says so.
    keeps_payment_records: bool


class DeletionCancelledResponse(ResponseModel):
    """The pending deletion is undone."""

    status: Literal["cancelled"]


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
