"""Telling a WhatsApp-only person that their account was paused or unpaused (D102, D117).

Telegram people hear at once from the web back end (web/routes/freezing.py). Yosan never
writes first on WhatsApp, so there the news waits as `users.freeze_notice_due_at` for the
person's next message, like a password change (ava/signin/password_notices.py).

The mark means "what they were last told is no longer true", so each Freeze or Unfreeze
flips it: paused and unpaused before they write cancel out, and nothing is told. What is
told is read from the account when it's handed over, so it is always the state right then.
The admin's reason is never read here.
"""

import uuid
from datetime import datetime
from typing import Literal

from sqlalchemy import case, null, select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.tables import users
from ava.whatsapp.notices import is_whatsapp_only

type FreezeState = Literal["frozen", "unfrozen"]


async def flip_freeze_notice(
    connection: AsyncConnection, user_id: uuid.UUID, now: datetime
) -> None:
    """Call once for each Freeze or Unfreeze that really changed the account. Someone the
    web tells on Telegram is owed nothing, even if a notice waited from before they had it."""
    due_at = null()
    if await is_whatsapp_only(connection, user_id):
        due_at = case((users.c.freeze_notice_due_at.is_(None), now), else_=null())
    await connection.execute(
        update(users).where(users.c.user_id == user_id).values(freeze_notice_due_at=due_at)
    )


async def take_freeze_notice(connection: AsyncConnection, user_id: uuid.UUID) -> FreezeState | None:
    """The account's state now, when the person hasn't heard of it, and marked told; None
    when nothing is owed. The row is locked, so two messages at once take one notice."""
    row = (
        await connection.execute(
            select(users.c.freeze_notice_due_at, users.c.frozen_at)
            .where(users.c.user_id == user_id)
            .with_for_update()
        )
    ).first()
    if row is None or row.freeze_notice_due_at is None:
        return None
    await connection.execute(
        update(users).where(users.c.user_id == user_id).values(freeze_notice_due_at=None)
    )
    return "unfrozen" if row.frozen_at is None else "frozen"
