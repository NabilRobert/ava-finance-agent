"""What Ava's WhatsApp routes answer (api/whatsapp.py, D69-D71, D89).

ava_client/whatsapp.py mirrors each, with the HTTP status beside the answer where the service
reads it. Times are ISO text as `datetime.isoformat()` writes it, as the routes always sent.
"""

import uuid
from collections.abc import Mapping
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

from ava.api.announcement_chats import ChatAnnouncementResponse
from ava.api.ledger_models import FieldChangeResponse
from ava.api.plan_reminders import PlanReminderJson
from ava.metadata.vocabulary import ApprovalStatus
from ava.parsing.amount import Currency
from ava.people.freeze_notices import FreezeState
from ava.people.setup import TimeZoneCode
from ava.reports.vocabulary import ReplyKey, ReportKind
from ava.whatsapp.connect import ClaimStatus
from ava.whatsapp.owner_telegram import OwnerTelegram
from ava.whatsapp.signup import SignUpStatus


class ConnectCodeResponse(BaseModel):
    """A connect code for a signed-in person, and how to send it to Yosan's number."""

    code: str
    message: str  # what the person sends: "HUBUNGKAN <code>"
    expires_at: str  # ISO time
    minutes: int  # how long the code works
    number: str  # Yosan's WhatsApp number
    link: str  # a wa.me link with the message typed in


class WhatsAppChatResponse(BaseModel):
    """Whether Yosan has a WhatsApp number, and the link that opens its chat. Nothing about
    any person, so the web may show it to anyone (the sign-in page's "Chat on WhatsApp")."""

    is_on: bool
    chat_link: str | None  # wa.me/<number> with nothing typed; None while WhatsApp is off


class WhatsAppConnectionResponse(WhatsAppChatResponse):
    """The chat as above, and when this person connected their WhatsApp."""

    connected_at: str | None  # ISO time; None while no WhatsApp is connected
    is_only_way_in: bool  # connected, with no Telegram and no email: can't be disconnected
    # Connected, with no Telegram: their only chat, which only moves (bug 138, move.py).
    is_only_chat: bool
    is_move_waiting: bool  # a new chat said YA: the WhatsApp connected now has to send the code
    operator_contact: str | None  # whom to ask after losing the old number; None: not set


class DisconnectedResponse(BaseModel):
    """The person's WhatsApp is no longer connected."""

    status: Literal["disconnected"] = "disconnected"


class ClaimResponse(BaseModel):
    """Whose account a "HUBUNGKAN <code>" connects, masked."""

    status: ClaimStatus
    account: str | None  # the masked account when status is ask; None otherwise


class OwnerTelegramResponse(BaseModel):
    """Where the service tells the owner that this WhatsApp joined (bug 138d)."""

    telegram_user_id: int
    language: str | None  # None: the person never chose one
    connection_mark: int  # this connection, for the notice's "Not me" button

    @classmethod
    def of(cls, telegram: OwnerTelegram | None) -> "OwnerTelegramResponse | None":
        if telegram is None:
            return None
        return cls(
            telegram_user_id=telegram.telegram_user_id,
            language=telegram.language,
            connection_mark=telegram.connection_mark,
        )


class ConfirmationResponse(BaseModel):
    """The chat that claimed a code is connected to its account, or (`move_held`) waits for
    the account's WhatsApp to send the same code (bug 138)."""

    status: Literal["connected", "move_held"]
    user_id: uuid.UUID
    is_newcomer: bool  # this "YA" let a waiting web sign-up in (D87): the admin is told
    # Whom to ask, for someone who lost the old number: the operator the agreement names.
    # None: connected, or no operator is set.
    operator_contact: str | None = None
    owner_telegram: OwnerTelegramResponse | None = None  # None: held, or no Telegram


class UnconnectedChatResponse(BaseModel):
    """A chat no account has connected."""

    user_id: None = None


class BlockedChatResponse(BaseModel):
    """A chat no account has, which belonged to a blocked person the purge deleted (D91)."""

    user_id: None = None
    status: Literal["declined"] = "declined"


class WhatsAppPersonResponse(BaseModel):
    """The connected person behind a chat (ava/whatsapp/people.py: WhatsAppPerson)."""

    user_id: uuid.UUID
    status: ApprovalStatus
    needs_agreement: bool  # a newer agreement is owed: shown and accepted in the chat
    needs_terms: bool  # only WhatsApp's clauses are owed (D90)
    language: str | None  # the one they chose, else Telegram's; None when unknown
    is_deleting: bool  # their deletion waits out its grace period
    home_currency: Currency  # shown by the chat's settings word (D113)
    time_zone: TimeZoneCode | None  # its setup code; None for a zone the setup doesn't offer
    today: date  # the date where they are, as their entries are dated (D128)


# What POST /v1/whatsapp/people answers, told apart by `user_id` and `status`.
type ChatPersonResponse = UnconnectedChatResponse | BlockedChatResponse | WhatsAppPersonResponse


class WhatsAppSummaryResponse(BaseModel):
    """Yesterday's summary for a WhatsApp-only person, once a day (W6)."""

    # DaySummary.as_json() (ava/entries/daily_summary.py), the shape the bot's summaries
    # have; None when none is due. A Mapping, not a dict, so as_json()'s TypedDict fits
    # (a TypedDict isn't a dict[str, object]); Pydantic still sends a plain JSON object.
    summary: Mapping[str, object] | None


class SignUpResponse(BaseModel):
    """What a "setuju" did: see SignUpStatus."""

    status: SignUpStatus
    user_id: uuid.UUID | None  # None when taken or blocked


class DueFixResponse(BaseModel):
    """An admin's fix to one of the person's entries, named as the entry is."""

    transaction_name: str
    currency: str
    changes: dict[str, FieldChangeResponse]


class DueReplyResponse(BaseModel):
    """The admin's reply to one of the person's reports (D98)."""

    reference: str  # names the report, as the admin's inbox does
    kind: ReportKind
    reply: ReplyKey
    reason: str | None  # what the admin typed (D97, D159); None: fixed words only


class PlanNoticeResponse(BaseModel):
    """What the admin decided on their plan's payment, or that the plan began (D134)."""

    state: Literal["approved", "rejected", "undone", "active"]
    code: str | None  # None unless approved
    reason: str | None  # the admin's own words; None unless rejected
    active_until: date | None  # the last paid day; None once rejected or undone
    starts_by: date | None  # when it starts without the code; None unless approved
    # None unless rejected or undone while the account is frozen for not paying (D160).
    deleted_on: date | None


class ReturnedPaymentResponse(BaseModel):
    """Money the admin sent back (D146)."""

    months: int  # of the payment it was for
    returned_on: date


class ToldNotices(BaseModel):
    """What one reply told, as it was read, so marking it touches nothing that came after
    (bug 139). Sent back by the service once every message of the reply went."""

    freeze_state: FreezeState | None = None  # the state told; None when no pause notice was sent
    fix_ids: list[uuid.UUID] = Field(default_factory=list[uuid.UUID])
    report_ids: list[uuid.UUID] = Field(default_factory=list[uuid.UUID])
    password_changed_at: datetime | None = None  # the change told of; None when none was
    email_set_at: datetime | None = None  # the email change told of (bug 138b); None when none was
    signed_in_at: datetime | None = None  # the time "since" told of; None when none was
    # The holdings deletion reminded of, by its time (D119); None when none was.
    holdings_delete_after: datetime | None = None
    lost_sheet_at: datetime | None = None  # the lost sheet told of (D120); None when none was
    terms_version: int | None = None  # the changed terms told of; None when none were
    plan_due_at: datetime | None = None  # the plan notice told of (D134); None when none was
    returned_request_ids: list[uuid.UUID] = Field(default_factory=list[uuid.UUID])  # D146
    plan_reminder: PlanReminderJson | None = None  # the plan reminder told of (D138); None if none
    announcement_ids: list[uuid.UUID] = Field(default_factory=list[uuid.UUID])  # D142
    is_username_asked: bool = False  # the username question went (D144)


class UsernameQuestionResponse(BaseModel):
    """Choose a Yosan username (D144)."""

    suggestion: str  # a free one to offer, worked out now and never saved
    is_reminder: bool  # asked before: the weekly reminder's words, not the first notice's


class WhatsAppNoticesResponse(BaseModel):
    """What a person is owed with their next reply; by default nothing. Nothing is marked told
    until the service sends `told` back (POST .../notices/told)."""

    # Their account was paused or unpaused since they last heard (D117): how it is now.
    # None when they know.
    freeze_state: FreezeState | None = None
    fixes: list[DueFixResponse] = Field(default_factory=list[DueFixResponse])
    # The first web sign-in since they were last told of one (D117), on their own clock.
    # None when nothing is owed.
    signed_in_at: datetime | None = None
    # When their password was changed on the web (D92); None when no change is owed.
    password_changed_at: datetime | None = None
    # When an email was last added or changed (bug 138b); None when no change is owed.
    email_set_at: datetime | None = None
    # The day their holdings are deleted, when that is a day away (D119); None otherwise.
    holdings_deleted_on: date | None = None
    # When Yosan lost their Google Sheet (D120); None when no loss is owed.
    lost_sheet_at: datetime | None = None
    lost_sheet_reason: str | None = None  # "not_found" or "forbidden"; None when none is owed
    # The admin's replies to their reports (D98).
    report_replies: list[DueReplyResponse] = Field(default_factory=list[DueReplyResponse])
    # The changed-terms message, whole and in their language, link included (D106); None
    # when no changed-terms notice is owed.
    terms_notice: str | None = None
    plan: PlanNoticeResponse | None = None  # None when nothing about a plan is owed (D134)
    # Money sent back to them, oldest first (D146).
    returned_payments: list[ReturnedPaymentResponse] = Field(
        default_factory=list[ReturnedPaymentResponse]
    )
    # Their plan is ending (D138); None when none is owed.
    plan_reminder: PlanReminderJson | None = None
    # The admin's big and maintenance announcements, oldest first (D142).
    announcements: list[ChatAnnouncementResponse] = Field(
        default_factory=list[ChatAnnouncementResponse]
    )
    username: UsernameQuestionResponse | None = None  # None when not asked (D144)
    told: ToldNotices
