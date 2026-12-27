"""Telling a WhatsApp-only person that someone signed in to the web as them (2.2, D117).

Telegram people hear at once, from the web back end (web/signin_notice.py). Yosan never
writes first on WhatsApp, so there the notice waits as `users.signin_notice_due_at` for the
person's next message, like a password change (password_notices.py).

It is queued inside the sign-in's own transaction, so it needs no call of its own that
could slow the sign-in down, fail it or be lost. Only the time is kept, never the browser,
and only the first sign-in's since the person was last told: the notice says "since" that
time, so one covers every sign-in after it, a stranger's and their own.
"""

import uuid
from datetime import datetime

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.tables import users
from ava.request.owners import person_zone
from ava.whatsapp.notices import is_whatsapp_only


async def queue_signin_notice(
    connection: AsyncConnection, user_id: uuid.UUID, now: datetime
) -> None:
    """Keeps the notice for a WhatsApp-only person's next reply; a time already waiting
    stays. Telegram people are told by the web at once, so nothing is kept for them."""
    if not await is_whatsapp_only(connection, user_id):
        return
    first = func.coalesce(users.c.signin_notice_due_at, now)
    await connection.execute(
        update(users).where(users.c.user_id == user_id).values(signin_notice_due_at=first)
    )


async def take_signin_notice(connection: AsyncConnection, user_id: uuid.UUID) -> datetime | None:
    """The first sign-in's time, on the person's own clock, now marked told; None when
    nothing is owed. The row is locked, so two messages at once take one notice."""
    due_at = await connection.scalar(
        select(users.c.signin_notice_due_at).where(users.c.user_id == user_id).with_for_update()
    )
    if due_at is None:
        return None
    await connection.execute(
        update(users).where(users.c.user_id == user_id).values(signin_notice_due_at=None)
    )
    return due_at.astimezone(await person_zone(connection, user_id))
