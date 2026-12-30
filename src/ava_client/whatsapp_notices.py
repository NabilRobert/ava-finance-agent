"""The notices Ava keeps for a WhatsApp-only person's next reply, as JSON (D89, D98, D117).

Ava's side is ava/api/whatsapp_notices.py; the calls are on ava_client.whatsapp.WhatsApp.
"""

from typing import Literal, TypedDict

from ava_client.announcements import ChatAnnouncementJson
from ava_client.plan_reminders import PlanReminderJson
from ava_client.reports import RepliedKindName, ReplyKeyName


class FieldChangeJson(TypedDict):
    """One fixed field's value before and after, as Ava's FieldChangeResponse."""

    before: str | int | None
    after: str | int | None


class DueFixJson(TypedDict):
    """An admin's fix owed to the person, as Ava's DueFixResponse."""

    transaction_name: str
    currency: str
    changes: dict[str, FieldChangeJson]


class DueReplyJson(TypedDict):
    """The admin's reply to one of the person's reports (Ava's DueReplyResponse, D98)."""

    reference: str  # names the report, as the admin's inbox does
    kind: RepliedKindName
    reply: ReplyKeyName
    reason: str | None  # what the admin typed (D97, D159); None: fixed words only


class UsernameQuestionJson(TypedDict):
    """Choose a Yosan username (D144)."""

    suggestion: str  # a free one to offer, worked out now and never saved
    is_reminder: bool  # asked before: the weekly reminder's words, not the first notice's


class PlanNoticeJson(TypedDict):
    """The admin's decision on a plan's payment, or the plan's start (PlanNoticeResponse)."""

    state: Literal["approved", "rejected", "undone", "active"]
    code: str | None  # None unless approved
    reason: str | None  # None unless rejected
    active_until: str | None  # ISO date of the last paid day; None once rejected or undone
    starts_by: str | None  # ISO date it starts without the code; None unless approved
    # ISO date; None unless rejected or undone while the account is frozen for not paying (D160).
    deleted_on: str | None


class ReturnedPaymentJson(TypedDict):
    """Money the admin sent back (ReturnedPaymentResponse, D146)."""

    months: int  # of the payment it was for
    returned_on: str  # ISO date


class ToldNoticesJson(TypedDict):
    """What one reply told, as Ava read it (ToldNotices): sent back once the reply went."""

    freeze_state: Literal["frozen", "unfrozen"] | None  # None: no pause notice was sent
    fix_ids: list[str]
    report_ids: list[str]
    password_changed_at: str | None  # ISO time of the change told of; None when none was
    email_set_at: str | None  # ISO time of the email change told of; None when none was
    signed_in_at: str | None  # ISO time "since" told of; None when none was
    holdings_delete_after: str | None  # ISO time of the deletion reminded of; None if none
    lost_sheet_at: str | None  # ISO time of the lost sheet told of; None when none was
    terms_version: int | None  # the changed terms told of; None when none were
    plan_due_at: str | None  # ISO time of the plan notice told of; None when none was
    returned_request_ids: list[str]  # the payments whose return was told (D146)
    plan_reminder: PlanReminderJson | None  # the plan reminder told of (D138); None if none
    announcement_ids: list[str]  # the admin's announcements told of (D142)
    is_username_asked: bool  # the username question went (D144)


class WhatsAppNoticesJson(TypedDict):
    """What a person is owed with their next reply (WhatsAppNoticesResponse); with Telegram
    beside WhatsApp, only their plan's payment (D141, D146).
    Nothing is marked told until `told` is sent back."""

    # The account was paused or unpaused since they last heard (D117); None when they know.
    freeze_state: Literal["frozen", "unfrozen"] | None
    fixes: list[DueFixJson]
    password_changed_at: str | None  # ISO time of a password change on the web; None if none
    email_set_at: str | None  # ISO time an email was added or changed (bug 138b); None if none
    # ISO time, on their own clock, of the first web sign-in since they were last told (D117).
    signed_in_at: str | None  # None if there was none
    # ISO date their holdings are deleted, when that is a day away (D119); None otherwise.
    holdings_deleted_on: str | None
    lost_sheet_at: str | None  # ISO time their Google Sheet was lost (D120); None if none owed
    lost_sheet_reason: str | None  # "not_found" or "forbidden"; None when none is owed
    report_replies: list[DueReplyJson]
    # The changed-terms message, whole and in their language (D106); None when none is owed.
    terms_notice: str | None
    plan: PlanNoticeJson | None  # None when nothing about a plan is owed (D134)
    returned_payments: list[ReturnedPaymentJson]  # oldest first (D146)
    plan_reminder: PlanReminderJson | None  # their plan is ending (D138); None when none is owed
    announcements: list[ChatAnnouncementJson]  # the admin's, oldest first (D142)
    username: UsernameQuestionJson | None  # None when they're not asked (D144)
    told: ToldNoticesJson
