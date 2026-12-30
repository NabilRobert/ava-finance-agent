"""Deletions that wait, after a backup is restored (bug 295): `ava deletions-reapply --yes`.

An Undo or an Unblock made after the backup is gone from it, while the request it undid is back,
often due the same night. Nobody can tell those from requests that still stand, so each gets the
full grace again: time for the person to press Undo, and for the admin to look.
"""

import uuid
from datetime import datetime

from sqlalchemy import ColumnElement, and_, tuple_, update
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from ava.content.asset_tables import holding_deletions
from ava.content.tables import pending_deletions
from ava.deletion.owners import GRACE_PERIOD
from ava.deletion.restore_list import ReapplyPlan


async def postpone_waiting_deletions(
    owner_engine: AsyncEngine, plan: ReapplyPlan, now: datetime
) -> int:
    """Moves each deletion due sooner to GRACE_PERIOD from `now`, never one to an earlier day;
    how many it moved. Those the deletion list shows were carried out already are left to
    `reapply_deleted`, so call this first: a failure there must not leave the others due."""
    async with owner_engine.begin() as connection:
        for user_id, deleted_at in plan.restored_holdings:
            await _mark_carried_out(connection, user_id, deleted_at)
        return await _postpone_owners(connection, plan, now) + await _postpone_holdings(
            connection, now
        )


async def _postpone_owners(connection: AsyncConnection, plan: ReapplyPlan, now: datetime) -> int:
    waiting = pending_deletions.c
    goes_again = [(owner.kind, owner.owner_id) for owner in plan.restored]
    moved = await connection.execute(
        update(pending_deletions)
        .where(
            waiting.delete_after < now + GRACE_PERIOD,
            tuple_(waiting.owner_kind, waiting.owner_id).not_in(goes_again),
        )
        .values(delete_after=now + GRACE_PERIOD)
    )
    return moved.rowcount


async def _postpone_holdings(connection: AsyncConnection, now: datetime) -> int:
    """Someone told of the earlier day is reminded again, the day before the new one."""
    moved = await connection.execute(
        update(holding_deletions)
        .where(_waits(), holding_deletions.c.delete_after < now + GRACE_PERIOD)
        .values(delete_after=now + GRACE_PERIOD, reminded_at=None)
    )
    return moved.rowcount


async def _mark_carried_out(
    connection: AsyncConnection, user_id: uuid.UUID, deleted_at: datetime
) -> None:
    """The restored request was carried out after the backup. Left waiting, it would also take
    what the person added since."""
    theirs = holding_deletions.c.user_id == user_id
    is_that_request = holding_deletions.c.requested_at <= deleted_at
    await connection.execute(
        update(holding_deletions)
        .where(and_(theirs, _waits(), is_that_request))
        .values(deleted_at=deleted_at)
    )


def _waits() -> ColumnElement[bool]:
    return holding_deletions.c.deleted_at.is_(None)
