"""The admin makes someone a test user, or ends it (D161): `users.is_test_user`, which
migration 0095 set for everyone there at D160's deploy.

A test user has Pribadi with no end and is never charged, reminded, frozen or deleted for not
paying. plan_on reads the mark each time, so an account frozen for not paying opens with this
one update, on every channel. Paid days and an open payment request aren't touched: once the
mark is gone, plan_on counts them as before, and an account whose free month is over is frozen
again at once.
"""

import uuid

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.tables import users
from ava.metadata.vocabulary import ApprovalStatus


async def make_test_user(connection: AsyncConnection, user_id: uuid.UUID) -> bool:
    """False when there is no such approved person, or they already are one."""
    return await _change_mark(connection, user_id, is_test_user=True)


async def end_test_user(connection: AsyncConnection, user_id: uuid.UUID) -> bool:
    """False when no approved test user has that id."""
    return await _change_mark(connection, user_id, is_test_user=False)


async def _change_mark(
    connection: AsyncConnection, user_id: uuid.UUID, *, is_test_user: bool
) -> bool:
    changed = await connection.scalar(
        update(users)
        .where(
            users.c.user_id == user_id,
            users.c.approval_status == ApprovalStatus.APPROVED,
            users.c.is_test_user.is_not(is_test_user),
        )
        .values(is_test_user=is_test_user)
        .returning(users.c.user_id)
    )
    return changed is not None
