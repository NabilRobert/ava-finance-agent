"""Telling someone their password changed, and their "Not me" (D92).

A password reset (forgot password) or a change on Account is told with "Not me". Telegram
people hear at once: the web back end sends the bot's notice (web/signin_notice.py).
Someone whose only chat is WhatsApp hears with their next reply, since Yosan never writes
first there, so the notice waits as `users.password_notice_due_at`, like the admin's fixes
(ava/whatsapp/notices.py). No email is sent: the email is only for sign-in codes and the
one welcome email (v8).

"Not me" ends every web session and removes the password, so whoever changed it is out and
can't sign in with it. The email stays, so the real owner signs in with a code and sets a
new one. The log names the Yosan id only.
"""

import logging
import uuid
from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.account_tables import account_emails
from ava.content.tables import users
from ava.signin.web_sessions import end_sessions, session_cut_off
from ava.whatsapp.notices import is_whatsapp_only

log = logging.getLogger(__name__)


async def queue_password_notice(
    connection: AsyncConnection, user_id: uuid.UUID, now: datetime
) -> None:
    """Keeps the notice for a WhatsApp-only person's next reply; Telegram people get it
    from the web at once, so nothing is kept for them."""
    if not await is_whatsapp_only(connection, user_id):
        return
    await connection.execute(
        update(users).where(users.c.user_id == user_id).values(password_notice_due_at=now)
    )


async def owed_password_notice(connection: AsyncConnection, user_id: uuid.UUID) -> datetime | None:
    """When the owed password change happened; None when nothing is owed. Nothing is
    marked: the service says once the message went (mark_password_notice_told)."""
    return await connection.scalar(
        select(users.c.password_notice_due_at).where(users.c.user_id == user_id)
    )


async def mark_password_notice_told(
    connection: AsyncConnection, user_id: uuid.UUID, told_at: datetime
) -> None:
    """The notice of the change at `told_at` was sent. A newer change since stays owed."""
    await connection.execute(
        update(users)
        .where(users.c.user_id == user_id, users.c.password_notice_due_at == told_at)
        .values(password_notice_due_at=None)
    )


async def remove_password_after_not_me(
    connection: AsyncConnection, user_id: uuid.UUID, now: datetime
) -> datetime | None:
    """Every web session ended and the password removed; the cut-off, or None when there's
    no such person. Notices still owed are dropped, a sign-in's too: this answers both.

    The email's row is changed before the person's, as every sign-in does: the other way
    round, a password sign-in at the same moment could deadlock with this (D117)."""
    cut_off = session_cut_off(now)
    await connection.execute(
        update(account_emails)
        .where(account_emails.c.user_id == user_id)
        .values(password_hash=None, password_set_at=None, password_failures=0)
    )
    if not await end_sessions(connection, user_id, cut_off):
        return None
    await connection.execute(
        update(users)
        .where(users.c.user_id == user_id)
        .values(password_notice_due_at=None, signin_notice_due_at=None)
    )
    log.info("Not me on a password notice: sessions ended, password removed for %s", user_id)
    return cut_off
