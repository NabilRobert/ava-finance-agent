"""After a claim: "YA" connects the chat, and the web or the bot can disconnect it (D71, W3).

With WEB_SIGNUP_ON, a "YA" may also let a waiting web sign-up in (D87, first_chat.py).

The code, the claim, the masked question and the one-phone rules are in connect.py. A "YA"
that would replace the WhatsApp of someone with no Telegram waits for that WhatsApp's
say-so (move.py, bug 138).
"""

import uuid
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from sqlalchemy import delete, exists, select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.account_tables import account_emails
from ava.content.tables import users
from ava.content.whatsapp_tables import whatsapp_accounts, whatsapp_connect_codes
from ava.metadata.vocabulary import ApprovalStatus
from ava.whatsapp.connect import WhatsAppChat, is_on_another_account, owner_of
from ava.whatsapp.first_chat import is_waiting_for_first_chat, let_in
from ava.whatsapp.move import connect_chat, hold_move, needs_old_chat
from ava.whatsapp.number_rows import is_waiting_for_lid
from ava.whatsapp.owner_telegram import OwnerTelegram, owner_telegram
from ava.whatsapp.terms import NOTICE_VERSION


@dataclass(frozen=True)
class Connected:
    """Whose account a "YA" joined, and whether it let a waiting web sign-up in (D87)."""

    user_id: uuid.UUID
    is_newcomer: bool
    owner_telegram: OwnerTelegram | None  # told there at once (138d); None: no Telegram


@dataclass(frozen=True)
class MoveHeld:
    """The "YA" would replace the WhatsApp of an account with no Telegram: it waits for that
    WhatsApp to send the same code (bug 138, move.py)."""

    user_id: uuid.UUID


@dataclass(frozen=True)
class _Claimed:
    user_id: uuid.UUID
    notice_version: int | None  # the clauses the question showed; None: never asked


async def confirm_connect(
    connection: AsyncConnection, chat: WhatsAppChat, now: datetime, is_web_signup_on: bool
) -> Connected | MoveHeld | None:
    """The chat answered "YA": accepts WhatsApp's clauses, connects it, and says whose
    account it joined, or that the move waits for the WhatsApp connected now. None when it
    holds no live code, the clauses changed since the question, the account isn't approved
    any more (nor a waiting web sign-up, with WEB_SIGNUP_ON), or the chat or its phone is
    someone else's. A chat still named by its number holds no claim (claim_connect_code
    refuses it), so it connects nothing."""
    if is_waiting_for_lid(chat):
        return None
    claimed = await _claimed_code(connection, chat, now)
    if claimed is None:
        return None
    is_newcomer = is_web_signup_on and await is_waiting_for_first_chat(connection, claimed.user_id)
    is_current = claimed.notice_version == NOTICE_VERSION
    if not is_current or not await _may_join(connection, chat, claimed.user_id, is_newcomer):
        await _use_up_code(connection, claimed.user_id)
        return None
    # Locked as a Telegram "Yes" locks it (ava/signin/chat_connect.py), so the two at once
    # can't both find the account with no chat (bug 138c).
    await connection.execute(
        select(users.c.user_id).where(users.c.user_id == claimed.user_id).with_for_update()
    )
    if await needs_old_chat(connection, claimed.user_id, chat):
        await hold_move(connection, claimed.user_id, now)  # the code stays for the old chat
        return MoveHeld(claimed.user_id)
    await _use_up_code(connection, claimed.user_id)
    await connect_chat(connection, claimed.user_id, chat, now)
    if is_newcomer:
        await let_in(connection, claimed.user_id)
    telegram = await owner_telegram(connection, claimed.user_id, now)
    return Connected(claimed.user_id, is_newcomer, telegram)


async def _claimed_code(
    connection: AsyncConnection, chat: WhatsAppChat, now: datetime
) -> _Claimed | None:
    """The live code this chat claimed, locked until the "YA" is done with it."""
    row = (
        await connection.execute(
            select(
                whatsapp_connect_codes.c.user_id, whatsapp_connect_codes.c.claimed_notice_version
            )
            .where(
                whatsapp_connect_codes.c.claimed_by == chat.whatsapp_id,
                whatsapp_connect_codes.c.expires_at > now,
            )
            .with_for_update()
        )
    ).first()
    return None if row is None else _Claimed(row.user_id, row.claimed_notice_version)


async def _use_up_code(connection: AsyncConnection, user_id: uuid.UUID) -> None:
    await connection.execute(
        delete(whatsapp_connect_codes).where(whatsapp_connect_codes.c.user_id == user_id)
    )


async def _may_join(
    connection: AsyncConnection, chat: WhatsAppChat, user_id: uuid.UUID, is_newcomer: bool
) -> bool:
    """The account is still approved (or a waiting web sign-up), and neither the chat nor
    its phone is another's. The claim checked the phone too, but kept it nowhere, so "YA"
    checks again (bug 59b)."""
    if not is_newcomer and not await _is_approved(connection, user_id):
        return False
    owner = await owner_of(connection, chat.whatsapp_id)
    if owner is not None and owner != user_id:
        return False
    return not await is_on_another_account(connection, chat, user_id)


async def _is_approved(connection: AsyncConnection, user_id: uuid.UUID) -> bool:
    status = await connection.scalar(
        select(users.c.approval_status).where(users.c.user_id == user_id)
    )
    return status == ApprovalStatus.APPROVED


class Disconnected(StrEnum):
    DONE = "done"
    NOT_CONNECTED = "not_connected"
    ONLY_WAY_IN = "only_way_in"  # nothing was changed
    ONLY_CHAT = "only_chat"  # no Telegram: nothing was changed (bug 138)


@dataclass(frozen=True)
class Connection:
    """A person's connected WhatsApp. It is their only way in with no Telegram and no email to
    sign in with: without it they could reach neither a chat nor the web, nor their own data
    (D118). With no Telegram it is their only chat, where they hear of sign-ins and answer
    "bukan saya": a web session alone may not disconnect it, or anyone signed in could cut
    the owner off and connect another phone (bug 138). It can only move (move.py)."""

    connected_at: datetime
    is_only_way_in: bool
    is_only_chat: bool


async def connection_of(connection: AsyncConnection, user_id: uuid.UUID) -> Connection | None:
    """None when no WhatsApp is connected."""
    has_email = exists().where(account_emails.c.user_id == users.c.user_id)
    has_no_telegram = users.c.telegram_user_id.is_(None)
    query = (
        select(whatsapp_accounts.c.connected_at, has_no_telegram & ~has_email, has_no_telegram)
        .join(users, users.c.user_id == whatsapp_accounts.c.user_id)
        .where(whatsapp_accounts.c.user_id == user_id)
    )
    row = (await connection.execute(query)).one_or_none()
    return Connection(row[0], row[1], row[2]) if row else None


async def disconnect(connection: AsyncConnection, user_id: uuid.UUID) -> Disconnected:
    """Forgets the person's WhatsApp, the number with it, unless it's their only way in or
    their only chat.

    The person's row is locked first, as removing the email locks it (api/account_email.py):
    done at once, the second waits and sees that the other way in has gone."""
    await connection.execute(
        select(users.c.user_id).where(users.c.user_id == user_id).with_for_update()
    )
    found = await connection_of(connection, user_id)
    if found is None:
        return Disconnected.NOT_CONNECTED
    if found.is_only_way_in:
        return Disconnected.ONLY_WAY_IN
    if found.is_only_chat:
        return Disconnected.ONLY_CHAT
    await connection.execute(
        delete(whatsapp_connect_codes).where(whatsapp_connect_codes.c.user_id == user_id)
    )
    await connection.execute(
        delete(whatsapp_accounts).where(whatsapp_accounts.c.user_id == user_id)
    )
    return Disconnected.DONE
