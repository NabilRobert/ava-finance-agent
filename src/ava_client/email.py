"""What Ava's email and account routes answer (D73, D74, D92), as the web back end and the bot
read them. Each mirrors the Pydantic model of the same name in `ava/api/email.py`,
`ava/api/code_reports.py`, `ava/api/account_email.py` or `ava/api/account_models.py`."""

from typing import Literal, TypedDict

# Ava's ApprovalStatus values: whether the person is let in.
type PersonStatus = Literal["pending", "approved", "declined"]


class CodeSentResponse(TypedDict):
    """A code was issued; a sign-in code is sent only if the inbox is on an account."""

    status: Literal["sent"]
    minutes: int  # how long the code works
    code_digits: int


class CodeReportResponse(TypedDict):
    """A report link was used (D97), mirroring `ava/api/code_reports.py`."""

    status: Literal["reported"]
    paused_until: str | None  # None when the token did nothing: used, expired or made up


class NewcomerByEmailResponse(TypedDict):
    """A right code for an inbox on no account, while web sign-up is on (D94)."""

    status: Literal["unregistered"]
    email: str  # the address as Ava checked it


class SignedInResponse(TypedDict):
    """The person a code or a password signed in, for the web to start their session."""

    user_id: str
    telegram_user_id: int | None  # None while no Telegram is connected (WhatsApp only)
    status: PersonStatus
    session_from: int  # the second the new session is stamped with, after any cut-off


class EmailVerifiedResponse(TypedDict):
    """The code was right: the address is saved and the email clause recorded."""

    status: Literal["verified"]


class SessionsEndedResponse(TypedDict):
    """Every web session ended at `ended_at`; this browser's new one starts at `session_from`."""

    ended_at: str
    session_from: int


class AccountResponse(TypedDict):
    """A person by user id (`GET /v1/people/{user_id}/account`), with the sign-in facts
    Account's card shows."""

    user_id: str
    status: PersonStatus
    display_name: str | None  # None once blocked (D91), or before Telegram gave one
    username: str | None  # None when their Telegram has no @name
    telegram_user_id: int | None  # None while no Telegram is connected
    email: str | None  # None until they add one
    has_password: bool
    password_min_length: int
    email_notice_version: int  # the email clause shown before adding an email
    has_chat: bool  # Telegram or WhatsApp is connected, so the email may be removed
    needs_agreement: bool
    needs_setup: bool  # approved and neither finished nor skipped the first setup (D43)
    chosen_language: str | None  # None until they pick one in the setup or on Account


class ConnectTokenResponse(TypedDict):
    """A one-time token for t.me/<bot>?start=connect_<token> (Connect Telegram, D73)."""

    token: str
    minutes: int  # how long the token works


class ChatClaimResponse(TypedDict):
    """The bot claimed the token: whose account it connects, masked."""

    masked_email: str


class ChatDeclinedResponse(TypedDict):
    """Not me: the token is gone and nothing was connected."""

    status: Literal["declined"]


class ChatConnectedResponse(TypedDict):
    """Connect: this Telegram is now the account's, and the person is let in (D78)."""

    status: Literal["connected"]
    user_id: str
    approval_status: PersonStatus
    language: str | None  # None when the account has no language yet


# What POST /v1/chat-connect/confirm answers; `status` says which.
type ChatConfirmResponse = ChatDeclinedResponse | ChatConnectedResponse
