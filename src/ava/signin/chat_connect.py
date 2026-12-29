"""Connect Telegram (D73, plan Q8): an email sign-up links its account to a Telegram chat.

1. The web page asks for a one-time token and opens `t.me/<bot>?start=connect_<token>`.
2. The bot claims it for the Telegram account that opened it and asks there: "Connect this
   Telegram to r***@gmail.com?". Showing the masked email catches a token that was shared.
3. On Yes the account gets that Telegram id and name and is let in (D78); on No the token
   is gone.

A token works for 5 minutes, once, and a new one replaces the old. A Telegram that already
has its own Yosan account is refused: there is no account merging in 2.2. So is an account
with a WhatsApp (bug 138c, D118): a web session alone, perhaps an intruder's, would give it
a Telegram, which ends the old WhatsApp's say-so over a move and its notices. No page
offers it; only a sign-up with no chat sees Connect Telegram. Only the hash
of the token is kept, as with the /web link (192 random bits, so a plain hash is enough).
"""

import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum

from sqlalchemy import case, delete, exists, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.account_tables import account_emails, chat_connect_codes
from ava.content.tables import users
from ava.content.whatsapp_tables import whatsapp_accounts
from ava.metadata.vocabulary import ApprovalStatus
from ava.offered_languages import handed_out_language
from ava.people.businesses import token_hash
from ava.signin.email_address import masked_email

CONNECT_LIFETIME = timedelta(minutes=5)
CONNECT_TOKEN_BYTES = 24


class Refusal(StrEnum):
    GONE = "gone"  # unknown, used, expired, or claimed by another Telegram
    HAS_ACCOUNT = "has_account"  # this Telegram already has its own Yosan account
    BLOCKED = "blocked"  # this Telegram belonged to a blocked person (D91, D94)
    HAS_WHATSAPP = "has_whatsapp"  # the account connected a WhatsApp after the token (138c)


class TokenRefusal(StrEnum):
    """Why an account gets no connect token."""

    HAS_TELEGRAM = "has_telegram"
    HAS_WHATSAPP = "has_whatsapp"  # bug 138c


@dataclass(frozen=True)
class Claim:
    masked_email: str


@dataclass(frozen=True)
class TelegramAccount:
    telegram_user_id: int
    display_name: str
    username: str | None


@dataclass(frozen=True)
class Connected:
    user_id: uuid.UUID
    status: str
    language: str | None


async def create_connect_token(
    connection: AsyncConnection, user_id: uuid.UUID, now: datetime
) -> str | TokenRefusal:
    """A fresh token for this account, or why it gets none."""
    has_telegram = await connection.scalar(
        select(exists().where(users.c.user_id == user_id, users.c.telegram_user_id.is_not(None)))
    )
    if has_telegram:
        return TokenRefusal.HAS_TELEGRAM
    if await _has_whatsapp(connection, user_id):
        return TokenRefusal.HAS_WHATSAPP
    token = secrets.token_urlsafe(CONNECT_TOKEN_BYTES)
    values = {
        "token_hash": token_hash(token),
        "expires_at": now + CONNECT_LIFETIME,
        "claimed_by_telegram_id": None,
    }
    statement = insert(chat_connect_codes).values(user_id=user_id, **values)
    await connection.execute(
        statement.on_conflict_do_update(index_elements=["user_id"], set_=values)
    )
    return token


async def _telegram_has_account(connection: AsyncConnection, telegram_user_id: int) -> bool:
    return bool(
        await connection.scalar(
            select(exists().where(users.c.telegram_user_id == telegram_user_id))
        )
    )


async def claim_connect_token(
    connection: AsyncConnection, token: str, telegram_user_id: int, now: datetime
) -> Claim | Refusal:
    """The bot's step: this Telegram opened the link. Returns the email to show."""
    if await _telegram_has_account(connection, telegram_user_id):
        return Refusal.HAS_ACCOUNT
    live = (
        chat_connect_codes.c.token_hash == token_hash(token),
        chat_connect_codes.c.expires_at > now,
    )
    claimed = await connection.scalar(
        update(chat_connect_codes)
        .where(*live)
        .where(
            chat_connect_codes.c.claimed_by_telegram_id.is_(None)
            | (chat_connect_codes.c.claimed_by_telegram_id == telegram_user_id)
        )
        .values(claimed_by_telegram_id=telegram_user_id)
        .returning(chat_connect_codes.c.user_id)
    )
    if claimed is None:
        return Refusal.GONE
    email = await connection.scalar(
        select(account_emails.c.email).where(account_emails.c.user_id == claimed)
    )
    return Claim(masked_email(email)) if email else Refusal.GONE


async def _take_claimed(
    connection: AsyncConnection, token: str, telegram_user_id: int, now: datetime
) -> uuid.UUID | None:
    """The account behind a live token this Telegram claimed; the token is spent."""
    return await connection.scalar(
        delete(chat_connect_codes)
        .where(
            chat_connect_codes.c.token_hash == token_hash(token),
            chat_connect_codes.c.expires_at > now,
            chat_connect_codes.c.claimed_by_telegram_id == telegram_user_id,
        )
        .returning(chat_connect_codes.c.user_id)
    )


async def confirm_connect(
    connection: AsyncConnection, token: str, account: TelegramAccount, now: datetime
) -> Connected | Refusal:
    """The person tapped Yes in the bot: the account gets this Telegram and is let in."""
    user_id = await _take_claimed(connection, token, account.telegram_user_id, now)
    if user_id is None:
        return Refusal.GONE
    # Locked as a WhatsApp "YA" locks it (ava/whatsapp/confirm.py): done at once, one waits
    # and sees the other's chat, so a Telegram never joins an account with a WhatsApp.
    await connection.execute(
        select(users.c.user_id).where(users.c.user_id == user_id).with_for_update()
    )
    if await _has_whatsapp(connection, user_id):
        return Refusal.HAS_WHATSAPP
    let_in = users.c.approval_status == ApprovalStatus.PENDING
    try:
        async with connection.begin_nested():  # a Telegram that signed up meanwhile
            row = (
                await connection.execute(
                    update(users)
                    # A cancelled sign-up is a shell waiting for the purge: never let in
                    # (bug 114). The token is spent all the same.
                    .where(users.c.user_id == user_id, users.c.signup_cancelled_at.is_(None))
                    .values(
                        telegram_user_id=account.telegram_user_id,
                        display_name=account.display_name,
                        username=account.username,
                        # A blocked account stays blocked; a pending one is let in (D78).
                        approval_status=case(
                            (let_in, ApprovalStatus.APPROVED), else_=users.c.approval_status
                        ),
                    )
                    .returning(users.c.approval_status, handed_out_language())
                )
            ).one_or_none()
    except IntegrityError:
        return Refusal.HAS_ACCOUNT
    if row is None:
        return Refusal.GONE
    return Connected(user_id, str(row.approval_status), row.language)


async def _has_whatsapp(connection: AsyncConnection, user_id: uuid.UUID) -> bool:
    return bool(
        await connection.scalar(select(exists().where(whatsapp_accounts.c.user_id == user_id)))
    )


async def decline_connect(
    connection: AsyncConnection, token: str, telegram_user_id: int, now: datetime
) -> bool:
    """The person tapped No: the token is gone, and nothing is linked."""
    return await _take_claimed(connection, token, telegram_user_id, now) is not None
