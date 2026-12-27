"""After a claim: "YA" connects the chat, and the web or the bot can disconnect it (D71, W3).

With WEB_SIGNUP_ON, a "YA" may also let a waiting web sign-up in (D87, first_chat.py).

The code, the claim, the masked question and the one-phone rules are in connect.py.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from sqlalchemy import delete, exists, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.account_tables import account_emails
from ava.content.tables import users
from ava.content.whatsapp_tables import whatsapp_accounts, whatsapp_connect_codes
from ava.metadata.vocabulary import ApprovalStatus
from ava.whatsapp.connect import WhatsAppChat, is_on_another_account, owner_of
from ava.whatsapp.first_chat import is_waiting_for_first_chat, let_in
from ava.whatsapp.number_rows import is_waiting_for_lid
from ava.whatsapp.terms import NOTICE_VERSION, accept_whatsapp_terms


@dataclass(frozen=True)
class Connected:
    """Whose account a "YA" joined, and whether it let a waiting web sign-up in (D87)."""

    user_id: uuid.UUID
    is_newcomer: bool


async def confirm_connect(
    connection: AsyncConnection, chat: WhatsAppChat, now: datetime, is_web_signup_on: bool
) -> Connected | None:
    """The chat answered "YA": accepts WhatsApp's clauses, connects it, and says whose
    account it joined. None when it holds no live code, the clauses changed since the
    question, the account isn't approved any more (nor a waiting web sign-up, with
    WEB_SIGNUP_ON), or the chat or its phone is someone else's. A chat still named by its
    number holds no claim (claim_connect_code refuses it), so it connects nothing."""
    if is_waiting_for_lid(chat):
        return None
    used = (
        await connection.execute(
            delete(whatsapp_connect_codes)
            .where(
                whatsapp_connect_codes.c.claimed_by == chat.whatsapp_id,
                whatsapp_connect_codes.c.expires_at > now,
            )
            .returning(
                whatsapp_connect_codes.c.user_id, whatsapp_connect_codes.c.claimed_notice_version
            )
        )
    ).first()
    if used is None or used.claimed_notice_version != NOTICE_VERSION:
        return None
    is_newcomer = is_web_signup_on and await is_waiting_for_first_chat(connection, used.user_id)
    if not await _may_join(connection, chat, used.user_id, is_newcomer):
        return None
    values = {"whatsapp_id": chat.whatsapp_id, "phone": chat.phone, "connected_at": now}
    statement = insert(whatsapp_accounts).values(user_id=used.user_id, **values)
    # Connecting again (a new phone, a new LID) replaces the person's older WhatsApp.
    await connection.execute(
        statement.on_conflict_do_update(index_elements=["user_id"], set_=values)
    )
    await accept_whatsapp_terms(connection, used.user_id, NOTICE_VERSION, now)
    if is_newcomer:
        await let_in(connection, used.user_id)
    return Connected(used.user_id, is_newcomer)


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


@dataclass(frozen=True)
class Connection:
    """A person's connected WhatsApp. It is their only way in with no Telegram and no email to
    sign in with: without it they could reach neither a chat nor the web, nor their own data
    (D118)."""

    connected_at: datetime
    is_only_way_in: bool


async def connection_of(connection: AsyncConnection, user_id: uuid.UUID) -> Connection | None:
    """None when no WhatsApp is connected."""
    has_email = exists().where(account_emails.c.user_id == users.c.user_id)
    query = (
        select(whatsapp_accounts.c.connected_at, users.c.telegram_user_id.is_(None) & ~has_email)
        .join(users, users.c.user_id == whatsapp_accounts.c.user_id)
        .where(whatsapp_accounts.c.user_id == user_id)
    )
    row = (await connection.execute(query)).one_or_none()
    return Connection(row[0], row[1]) if row else None


async def disconnect(connection: AsyncConnection, user_id: uuid.UUID) -> Disconnected:
    """Forgets the person's WhatsApp, the number with it, unless it's their only way in.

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
    await connection.execute(
        delete(whatsapp_connect_codes).where(whatsapp_connect_codes.c.user_id == user_id)
    )
    await connection.execute(
        delete(whatsapp_accounts).where(whatsapp_accounts.c.user_id == user_id)
    )
    return Disconnected.DONE
