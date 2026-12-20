"""What Ava's email routes answer (D74, D92), as the web back end reads them. Each mirrors the
Pydantic model of the same name in `ava/api_email.py` or `ava/api_account_email.py`."""

from typing import Literal, TypedDict

# Ava's ApprovalStatus values: whether the person is let in.
type PersonStatus = Literal["pending", "approved", "declined"]


class CodeSentResponse(TypedDict):
    """A code was issued; a sign-in code is sent only if the inbox is on an account."""

    status: Literal["sent"]
    minutes: int  # how long the code works
    code_digits: int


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


class AccountSignInWays(TypedDict):
    """The sign-in fields of `GET /v1/people/{user_id}/account` that Account's card shows."""

    email: str | None  # None until they add one
    has_password: bool
    password_min_length: int
    telegram_user_id: int | None  # None while no Telegram is connected
    username: str | None  # None when their Telegram has no @name
    email_notice_version: int  # the email clause shown before adding an email
    has_chat: bool  # Telegram or WhatsApp is connected, so the email may be removed
