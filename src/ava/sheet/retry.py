"""🔁 Coba lagi on a lost or paused sheet (design, section 3): the person shared it again, or
the request Google refused may have been fixed since, so Yosan tries one real write at once
and says whether it worked.

The full connect check can't run here, because the sheet holds Yosan's tabs and isn't empty.
So the connection is marked connected with no record of its last write (a write that
changes nothing would otherwise be skipped, and a Viewer share would go unnoticed). Then the
same update the queue runs is run right away:
- it writes: the sheet is back, and the loss is forgotten;
- Google refuses Yosan's own request: paused again, and the admin's log has a new line;
- Google refuses the sheet again: the update has marked it lost once more. `reopen` already marked
  it told at the same moment, so the bot's loop, which lists only losses after the last
  telling, never sends a second message for what the person is reading in the answer;
- Google is busy: the queue tries again in a minute, as for any update.
"""

import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from ava.content.sheet_tables import SheetStatus, sheet_connections
from ava.database.owner_scope import scope_to
from ava.metadata.records import Owner
from ava.metadata.vocabulary import OwnerKind
from ava.sheet.changed_tabs import Render
from ava.sheet.connect import ConnectProblem
from ava.sheet.google import SheetsErrorKind
from ava.sheet.services import SheetServices
from ava.sheet.update import Outcome, update_sheet


class RetryAnswer(StrEnum):
    CONNECTED = "connected"
    CANT_OPEN = ConnectProblem.CANT_OPEN.value
    VIEWER_ONLY = ConnectProblem.VIEWER_ONLY.value
    GOOGLE_BUSY = ConnectProblem.GOOGLE_BUSY.value
    PAUSED = "paused"  # Google refused Yosan's own request: the admin is told


BACK = frozenset({Outcome.WRITTEN, Outcome.SKIPPED_SAME})
STUCK = (SheetStatus.LOST, SheetStatus.PAUSED)  # what Coba lagi can bring back


async def reopen(connection: AsyncConnection, user_id: uuid.UUID, now: datetime) -> bool:
    """A lost or paused sheet marked connected again, with no last write and told as of `now`
    (pass `try_again` the same `now`); False when it's neither. Runs in the person's scope (the
    route's gates set it)."""
    reopened = await connection.execute(
        update(sheet_connections)
        .where(
            sheet_connections.c.user_id == user_id,
            sheet_connections.c.status.in_(STUCK),
        )
        .values(status=SheetStatus.CONNECTED, lost_reason=None, written_hash=None, lost_told_at=now)
    )
    return reopened.rowcount > 0


async def try_again(
    engine: AsyncEngine, services: SheetServices, user_id: uuid.UUID, now: datetime, render: Render
) -> RetryAnswer:
    """After `reopen`: one update now, and what it means for the person."""
    outcome = await update_sheet(engine, services, user_id, now, render)
    async with engine.begin() as connection:
        await scope_to(connection, Owner(kind=OwnerKind.USER, owner_id=user_id), user_id)
        if outcome in BACK:
            await _forget_loss(connection, user_id)
            return RetryAnswer.CONNECTED
        if outcome == Outcome.LOST:
            return await _still_lost(connection, user_id)
        if outcome == Outcome.PAUSED:
            return RetryAnswer.PAUSED
    return RetryAnswer.GOOGLE_BUSY  # RETRY: queued again, like any busy update


async def _forget_loss(connection: AsyncConnection, user_id: uuid.UUID) -> None:
    await connection.execute(
        update(sheet_connections)
        .where(sheet_connections.c.user_id == user_id)
        .values(lost_at=None, lost_told_at=None)
    )


async def _still_lost(connection: AsyncConnection, user_id: uuid.UUID) -> RetryAnswer:
    reason = await connection.scalar(
        select(sheet_connections.c.lost_reason).where(sheet_connections.c.user_id == user_id)
    )
    if reason == SheetsErrorKind.FORBIDDEN:
        return RetryAnswer.VIEWER_ONLY
    return RetryAnswer.CANT_OPEN
