"""Cancelling a web sign-up that never connected a chat (bugs 111 and 112).

A web sign-up waits, pending, on Connect Telegram until a chat is linked (D73). Before that
it holds only an email, the agreement's acceptance and maybe a password: no entries, no
chat, and the admin hasn't been told (D23). So it can be cancelled outright, two ways:

- its own page's "Cancel sign-up" (`DELETE /v1/people/{user_id}/signup`);
- the inbox's owner adding the address to another account, once its code proves the inbox
  (`api/account_email.py: add_email`). Whoever holds the inbox could sign into the sign-up
  anyway, so handing the address over gives them nothing new. An approved, declined or
  connected account never gives its address up.

Cancelling frees the address at once, withdraws any Telegram or WhatsApp connect code (so a
link opened later can't let the shell in), ends its web sessions, and marks it. Ava's own
login may not delete people (migration 0019), so the daily purge deletes the marked row
(`deletion/unconnected.py`).
"""

import uuid
from datetime import datetime

from sqlalchemy import ColumnElement, delete, exists, select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.account_tables import account_emails, chat_connect_codes
from ava.content.tables import users
from ava.content.whatsapp_tables import whatsapp_accounts, whatsapp_connect_codes
from ava.metadata.vocabulary import ApprovalStatus
from ava.signin.web_sessions import end_sessions, session_cut_off


def is_chatless_pending() -> ColumnElement[bool]:
    """Users still pending with no chat: no Telegram id and no WhatsApp row."""
    has_whatsapp = exists(
        select(whatsapp_accounts.c.user_id).where(whatsapp_accounts.c.user_id == users.c.user_id)
    )
    return (
        (users.c.approval_status == ApprovalStatus.PENDING)
        & users.c.telegram_user_id.is_(None)
        & ~has_whatsapp
    )


async def is_unconnected_signup(connection: AsyncConnection, user_id: uuid.UUID) -> bool:
    """Whether this account is a web sign-up still waiting for its first chat: pending, no
    chat, with an email (the email is what makes it a web sign-up, not an older account)."""
    has_email = exists(select(account_emails.c.user_id).where(account_emails.c.user_id == user_id))
    found = await connection.scalar(
        select(users.c.user_id).where(users.c.user_id == user_id, is_chatless_pending(), has_email)
    )
    return found is not None


async def cancel_signup(connection: AsyncConnection, user_id: uuid.UUID, now: datetime) -> bool:
    """Cancels an unconnected web sign-up; False, changing nothing, for any other account."""
    if not await is_unconnected_signup(connection, user_id):
        return False
    await connection.execute(delete(account_emails).where(account_emails.c.user_id == user_id))
    await connection.execute(
        delete(chat_connect_codes).where(chat_connect_codes.c.user_id == user_id)
    )
    await connection.execute(
        delete(whatsapp_connect_codes).where(whatsapp_connect_codes.c.user_id == user_id)
    )
    await connection.execute(
        update(users).where(users.c.user_id == user_id).values(signup_cancelled_at=now)
    )
    await end_sessions(connection, user_id, session_cut_off(now))
    return True
