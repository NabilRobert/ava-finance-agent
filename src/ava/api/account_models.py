"""What the account routes answer: who a web session's person is (api/account.py) and Connect
Telegram's token, claim and confirm (api/chat_connect.py, D73).

ava_client/email.py mirrors each as a TypedDict of the same name, for the web back end and
the bot.
"""

import uuid
from typing import Literal

from pydantic import BaseModel

from ava.metadata.vocabulary import ApprovalStatus


class AccountResponse(BaseModel):
    """A person by user id, as GET /v1/people/telegram/{id} answers by Telegram id, plus
    where they can be reached and the sign-in facts Account's card shows."""

    user_id: uuid.UUID
    status: ApprovalStatus
    display_name: str | None  # None once blocked (D91), or before Telegram gave one
    username: str | None  # None when their Telegram has no @name
    telegram_user_id: int | None  # None while no Telegram is connected
    email: str | None  # as they typed it; None until they add one
    has_password: bool
    password_min_length: int  # for the page's hint, never typed there
    email_notice_version: int  # the clause adding an email shows (D92)
    has_chat: bool  # Telegram or WhatsApp is connected: the email may be removed
    needs_agreement: bool
    needs_setup: bool  # approved and neither finished nor skipped the first setup (D43)
    chosen_language: str | None  # None until they pick one in the setup or on Account
    is_frozen: bool  # the admin froze the account at their request (D102): the web's banner
    yosan_username: str | None  # their username in Yosan (D144); None: not set yet
    needs_username: bool  # let in, not frozen, and no username yet: the web asks first


class ConnectTokenResponse(BaseModel):
    """A one-time token for t.me/<bot>?start=connect_<token>."""

    token: str
    minutes: int  # how long the token works


class ChatClaimResponse(BaseModel):
    """The bot claimed the token for this Telegram: whose account it connects, masked."""

    masked_email: str  # r***@gmail.com


class ChatDeclinedResponse(BaseModel):
    """Not me: the token is gone and nothing was connected."""

    status: Literal["declined"] = "declined"


class SignUpCancelledResponse(BaseModel):
    """The unconnected web sign-up is cancelled: its email is free and its sessions ended."""

    status: Literal["cancelled"] = "cancelled"


class ChatConnectedResponse(BaseModel):
    """Connect: this Telegram is now the account's, and the person is let in (D78)."""

    status: Literal["connected"] = "connected"
    user_id: uuid.UUID
    approval_status: ApprovalStatus
    language: str | None  # the account's language, None when it has none yet
