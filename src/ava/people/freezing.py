"""The admin's Freeze (D102): pause using a person's data, at their request (agreement v8).

A frozen account stays approved and keeps everything; nothing is deleted or scheduled for
deletion. While it is frozen, Yosan records nothing new for the person and answers nothing:
the gates refuse every request whose use is "record" (request/gates.py: check_people), and
the daily jobs pass them by (`not_frozen`). Reading, the spreadsheet download, correcting
or deleting their own entries, reports, deleting the account and Unfreeze all still work,
as they are the person's rights. Unlike Block, a Freeze ends no session and keeps the name.

Only an approved person can be frozen: a newcomer has nothing to pause, and Block already
shuts a blocked one. Unfreeze clears the reason too, so no history is kept (D102). A
WhatsApp-only person hears of either with their next reply (freeze_notices.py, D117).
"""

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import ColumnElement, exists, select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.tables import users
from ava.metadata.vocabulary import ApprovalStatus
from ava.offered_languages import handed_out_language
from ava.people.freeze_notices import flip_freeze_notice


@dataclass(frozen=True)
class FrozenChange:
    """Whom to tell that a Freeze began or ended, in their own language."""

    telegram_user_id: int | None  # None: no Telegram, so WhatsApp tells them when they write
    language: str | None  # None: the default language (Indonesian)


async def freeze_person(
    connection: AsyncConnection, user_id: uuid.UUID, reason: str, now: datetime
) -> FrozenChange | None:
    """Freezes an approved person; None if there's no such approved person or they're
    already frozen (the first freeze's time and reason stay)."""
    frozen = await connection.execute(
        update(users)
        .where(
            users.c.user_id == user_id,
            users.c.approval_status == ApprovalStatus.APPROVED,
            users.c.frozen_at.is_(None),
        )
        .values(frozen_at=now, frozen_reason=reason)
        .returning(users.c.telegram_user_id, handed_out_language())
    )
    row = frozen.first()
    if row is None:
        return None
    await flip_freeze_notice(connection, user_id, now)
    return FrozenChange(row.telegram_user_id, row.language)


async def unfreeze_person(
    connection: AsyncConnection, user_id: uuid.UUID, now: datetime
) -> FrozenChange | None:
    """Ends a Freeze and forgets its reason; None if they aren't frozen."""
    unfrozen = await connection.execute(
        update(users)
        .where(users.c.user_id == user_id, users.c.frozen_at.is_not(None))
        .values(frozen_at=None, frozen_reason=None)
        .returning(users.c.telegram_user_id, handed_out_language())
    )
    row = unfrozen.first()
    if row is None:
        return None
    await flip_freeze_notice(connection, user_id, now)
    return FrozenChange(row.telegram_user_id, row.language)


def not_frozen(user_id: ColumnElement[uuid.UUID]) -> ColumnElement[bool]:
    """For the daily jobs' queries, beside `not_pending`: the person isn't frozen. The
    lookup is aliased, so a query already reading `users` doesn't compare its own column
    with itself (which would leave out everyone once anyone is frozen). Being frozen for not
    paying is another rule (plans/plan_on.py: is_frozen_for_not_paying)."""
    frozen = users.alias("frozen_users")
    return ~exists().where(frozen.c.user_id == user_id, frozen.c.frozen_at.is_not(None))


async def is_frozen(connection: AsyncConnection, user_id: uuid.UUID) -> bool:
    """Whether the person is frozen now: for the web's banner."""
    frozen_at = await connection.scalar(select(users.c.frozen_at).where(users.c.user_id == user_id))
    return frozen_at is not None
