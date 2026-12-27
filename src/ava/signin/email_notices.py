"""Telling someone an email was added to or changed on their account, and their "Not me"
(bug 138b).

Someone who got into a web session could add their own email, then sign in with codes sent
to it, and nobody was told. Now it is told as a password change is (D92). Telegram people
hear at once: the web back end sends the bot's notice (web/signin_notice.py). Someone whose
only chat is WhatsApp hears with their next reply, since Yosan never writes first there, so
the notice waits as `users.email_notice_due_at`.

"Not me" removes the email on the account now, its password with it, and ends every web
session, so whoever added it can neither sign in with it nor reset the password through
it. It does all a password's or a sign-in's "Not me" does, so their notices still owed go
too. If the owner had changed the email themself since, they add it again.
"""

import logging
import uuid
from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.tables import users
from ava.signin.email_accounts import remove_email
from ava.signin.web_sessions import end_sessions, session_cut_off
from ava.whatsapp.notices import is_whatsapp_only

log = logging.getLogger(__name__)


async def queue_email_notice(
    connection: AsyncConnection, user_id: uuid.UUID, now: datetime
) -> None:
    """Keeps the notice for a WhatsApp-only person's next reply; Telegram people get it
    from the web at once, so nothing is kept for them."""
    if not await is_whatsapp_only(connection, user_id):
        return
    await connection.execute(
        update(users).where(users.c.user_id == user_id).values(email_notice_due_at=now)
    )


async def owed_email_notice(connection: AsyncConnection, user_id: uuid.UUID) -> datetime | None:
    """When the owed email change happened; None when nothing is owed. Nothing is marked:
    the service says once the message went (mark_email_notice_told)."""
    return await connection.scalar(
        select(users.c.email_notice_due_at).where(users.c.user_id == user_id)
    )


async def mark_email_notice_told(
    connection: AsyncConnection, user_id: uuid.UUID, told_at: datetime
) -> None:
    """The notice of the change at `told_at` was sent. A newer change since stays owed."""
    await connection.execute(
        update(users)
        .where(users.c.user_id == user_id, users.c.email_notice_due_at == told_at)
        .values(email_notice_due_at=None)
    )


async def remove_email_after_not_me(
    connection: AsyncConnection, user_id: uuid.UUID, now: datetime
) -> datetime | None:
    """The email and its password removed and every web session ended; the cut-off, or None
    when there's no such person. Every security notice still owed is dropped: this answers
    them all.

    The email's row goes before the person's row is changed, as every sign-in locks them:
    the other way round, a sign-in at the same moment could deadlock with this (D117)."""
    cut_off = session_cut_off(now)
    await remove_email(connection, user_id)
    if not await end_sessions(connection, user_id, cut_off):
        return None
    await connection.execute(
        update(users)
        .where(users.c.user_id == user_id)
        .values(email_notice_due_at=None, password_notice_due_at=None, signin_notice_due_at=None)
    )
    log.info("Not me on an email notice: email removed, sessions ended for %s", user_id)
    return cut_off
