"""Telling a WhatsApp-only person that their account was paused or unpaused (D102, D117).

Telegram people hear at once from the web back end (web/routes/freezing.py). Yosan never
writes first on WhatsApp, so there the news waits as `users.freeze_notice_due_at` for the
person's next message, like a password change (ava/signin/password_notices.py).

The mark means "what they were last told is no longer true", so each Freeze or Unfreeze
flips it: paused and unpaused before they write cancel out, and nothing is told. What is
told is read from the account just before the reply, and marked only once it was sent: if
the admin changed it in between, the change stays owed. The admin's reason is never read.
"""

import uuid
from datetime import datetime
from typing import Literal

from sqlalchemy import case, func, null, select, update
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


async def owed_freeze_notice(connection: AsyncConnection, user_id: uuid.UUID) -> FreezeState | None:
    """The account's state now, when the person hasn't heard of it; None when nothing is
    owed. Nothing is marked: the service says once the message went (mark_freeze_told)."""
    row = (
        await connection.execute(
            select(users.c.freeze_notice_due_at, users.c.frozen_at).where(
                users.c.user_id == user_id
            )
        )
    ).first()
    if row is None or row.freeze_notice_due_at is None:
        return None
    return "unfrozen" if row.frozen_at is None else "frozen"


async def mark_freeze_told(
    connection: AsyncConnection, user_id: uuid.UUID, told: FreezeState, now: datetime
) -> None:
    """They were just told `told`. Nothing is owed if that is still how the account is;
    otherwise the admin changed it since it was read, and the change is owed."""
    is_still_true = (
        users.c.frozen_at.is_(None) if told == "unfrozen" else users.c.frozen_at.is_not(None)
    )
    owed_since = func.coalesce(users.c.freeze_notice_due_at, now)
    await connection.execute(
        update(users)
        .where(users.c.user_id == user_id)
        .values(freeze_notice_due_at=case((is_still_true, null()), else_=owed_since))
    )
