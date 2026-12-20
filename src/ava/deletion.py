"""Deleting an owner, with a grace period (A8, phase 4, section 7).

When the user asks, Ava stops using the owner's data at once: the gates
refuse them, their cached answers are deleted and nothing new is written.
After the 3-day grace period the data is really deleted: files, entries,
memberships, the cache, the Ask threads (D37), the owner's data key (so copies in
backups can't be read) and the metadata, with a deletion row for the pipeline. Until
then the user can undo it.

The files on disk are removed after their rows' transaction commits. If that
removal fails, what is left can't be read anyway: its key is already gone.

Only the owner's login deletes people (D38, rule 8, as in the tracker): `ava
purge-deletions` runs daily with it, deletes at most two owners a day, and alerts
the admin on each. Anyone else due waits for the next day. One day's wait fits the
14-day promise (3 days' grace + up to 9 for backups to expire, docs/backups.md); a
longer queue doesn't, so the alert then says so. Ava's own login can't delete a user
or a business at all.
"""

import asyncio
import logging
import uuid
from collections.abc import Callable, Collection
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from typing import Any

from sqlalchemy import ColumnElement, case, delete, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from ava.answer_cache import forget_answers
from ava.blocked_list import list_if_blocked
from ava.content.tables import (
    businesses,
    pending_deletions,
    users,
)
from ava.deletion_content import delete_owner_rows, rows_of
from ava.file_store import FileStore
from ava.metadata.records import Owner
from ava.metadata.tables import deletions
from ava.metadata.vocabulary import ApprovalStatus, DeletionRequester, OwnerKind
from ava.metadata.writer import delete_owner_metadata
from ava.owner_scope import scope_to

logger = logging.getLogger(__name__)
MAX_DELETIONS_PER_DAY = 2  # the tracker's cap (D38, rule 8): a runaway job can't empty Ava
GRACE_PERIOD = timedelta(days=3)  # Arthur, 2026-12-04; 3 + 1 + 7 days fits the 14-day bar (N8)
# A blocked account's data goes a week after the Block unless the admin unblocks it (D91).
BLOCK_GRACE = timedelta(days=7)


async def owner_exists(connection: AsyncConnection, owner: Owner) -> bool:
    """So a deletion is never started for an id that names nobody."""
    table, column = (
        (users, users.c.user_id)
        if owner.kind == OwnerKind.USER
        else (businesses, businesses.c.business_id)
    )
    found = await connection.scalar(
        select(column).select_from(table).where(column == owner.owner_id)
    )
    return found is not None


async def request_deletion(
    connection: AsyncConnection,
    owner: Owner,
    now: datetime,
    grace: timedelta = GRACE_PERIOD,
    requested_by: DeletionRequester = DeletionRequester.PERSON,
) -> datetime:
    """Starts the grace period and returns the deadline. A pending deadline that is earlier
    is kept: asking twice keeps the first, and a shorter grace (a blocked person who asks
    to be deleted, D91) brings a later one forward. The row stays the person's once they
    asked, whoever asks after (bug 74), so neither Unblock nor the admin's Undo cancels it."""
    await scope_to(connection, owner)  # or row-level security hides the answers to forget
    await forget_answers(connection, owner)
    asked = insert(pending_deletions).values(
        owner_kind=owner.kind,
        owner_id=owner.owner_id,
        requested_at=now,
        delete_after=now + grace,
        requested_by=requested_by,
    )
    earlier = func.least(pending_deletions.c.delete_after, asked.excluded.delete_after)
    await connection.execute(
        asked.on_conflict_do_update(
            index_elements=[pending_deletions.c.owner_kind, pending_deletions.c.owner_id],
            set_={"delete_after": earlier, "requested_by": _stronger_requester(asked)},
        )
    )
    deadline = await connection.scalar(
        select(pending_deletions.c.delete_after).where(rows_of(pending_deletions, owner))
    )
    if deadline is None:
        raise LookupError("the pending deletion vanished while it was being created")
    return deadline


def _stronger_requester(asked: Any) -> ColumnElement[str]:
    """The person's request outranks the admin's, which outranks a Block's: Unblock cancels
    only a Block's, the admin's Undo only the admin's."""
    either = [pending_deletions.c.requested_by, asked.excluded.requested_by]
    return case(
        (or_(*(side == DeletionRequester.PERSON for side in either)), DeletionRequester.PERSON),
        (or_(*(side == DeletionRequester.ADMIN for side in either)), DeletionRequester.ADMIN),
        else_=DeletionRequester.BLOCK,
    )


async def pending_deadline(connection: AsyncConnection, owner: Owner) -> datetime | None:
    """When a pending deletion takes effect, or None when none is pending."""
    return await connection.scalar(
        select(pending_deletions.c.delete_after).where(rows_of(pending_deletions, owner))
    )


async def cancel_deletion(
    connection: AsyncConnection,
    owner: Owner,
    requested_by: Collection[DeletionRequester] = tuple(DeletionRequester),
) -> bool:
    """Undoes a deletion during its grace period, if one of `requested_by` asked for it;
    False if there was none. A person's sheet is made due: the grace period skipped its
    writes (src/ava/sheet/update.py).

    Never for a blocked person (D91): /undo is open to anyone, so a blocked person could
    otherwise cancel the deletion their Block scheduled. The admin's Unblock lifts the block
    first, then cancels only the Block's (bug 74)."""
    blocked = select(users.c.user_id).where(
        users.c.user_id == owner.owner_id, users.c.approval_status == ApprovalStatus.DECLINED
    )
    result = await connection.execute(
        delete(pending_deletions).where(
            rows_of(pending_deletions, owner),
            pending_deletions.c.requested_by.in_(list(requested_by)),
            ~blocked.exists(),
        )
    )
    if result.rowcount > 0 and owner.kind == OwnerKind.USER:
        await connection.execute(select(func.mark_sheet_due(owner.owner_id)))
    return result.rowcount > 0


async def _list_if_blocked(
    connection: AsyncConnection, user_id: uuid.UUID, now: datetime, key: bytes | None
) -> None:
    if key is not None:
        await list_if_blocked(connection, key, user_id, now.date())
        return
    status = await connection.scalar(
        select(users.c.approval_status).where(users.c.user_id == user_id)
    )
    if status == ApprovalStatus.DECLINED:
        raise MissingBlockedKeyError(
            "a blocked person is due for deletion but the purge has no blocked-list key: "
            "set AVA_MASTER_KEY for the jobs and run it again"
        )


class MissingBlockedKeyError(RuntimeError):
    """Deleting a blocked person without listing them would let them sign up again."""


@dataclass(frozen=True)
class DeletionRun:
    deleted: list[Owner]
    still_due: int  # owners past their grace period, left for the next day by the cap
    holdings_deleted: int = 0  # people whose holdings alone went the same run (D57)


async def _deleted_today(connection: AsyncConnection, now: datetime) -> int:
    start_of_day = datetime.combine(now.date(), time.min, tzinfo=now.tzinfo)
    deleted = await connection.scalar(
        select(func.count()).select_from(deletions).where(deletions.c.deleted_at >= start_of_day)
    )
    return deleted or 0


async def _due(connection: AsyncConnection, now: datetime) -> list[Owner]:
    rows = await connection.execute(
        select(pending_deletions.c.owner_kind, pending_deletions.c.owner_id)
        .where(pending_deletions.c.delete_after <= now)
        .order_by(pending_deletions.c.delete_after)
    )
    return [Owner(kind=kind, owner_id=owner_id) for kind, owner_id in rows.all()]


OnDeleted = Callable[[Owner, int], None]  # the owner just deleted, and how many still wait


async def purge_due_deletions(
    owner_engine: AsyncEngine,
    now: datetime,
    files: FileStore,
    on_deleted: OnDeleted | None = None,
    blocked_key: bytes | None = None,
) -> DeletionRun:
    """Deletes the owners whose grace period is over, oldest first, up to the day's cap;
    one transaction each. Needs the owner's login: Ava's own can't delete people.

    `on_deleted` runs right after each deletion commits, so a failure later in the run
    can't leave a committed deletion unannounced. `blocked_key` fingerprints a blocked
    person's chat identifiers before they go (src/ava/blocked_list.py)."""
    async with owner_engine.connect() as connection:
        room = max(0, MAX_DELETIONS_PER_DAY - await _deleted_today(connection, now))
        due = await _due(connection, now)
    still_due = len(due) - len(due[:room])
    for owner in due[:room]:
        await delete_owner_now(owner_engine, owner, now, files, blocked_key)
        if on_deleted is not None:
            on_deleted(owner, still_due)
    return DeletionRun(due[:room], still_due)


async def delete_owner_now(
    owner_engine: AsyncEngine,
    owner: Owner,
    now: datetime,
    files: FileStore,
    blocked_key: bytes | None = None,
) -> None:
    """Deletes one owner in one transaction, then their files. No cap, no grace: the
    callers decide (the daily job above, and re-applying the list after a restore).

    A blocked person goes on the blocked list in the same transaction (D91), so they are
    never deleted without it. Without `blocked_key` that would be lost, so it stops."""
    async with owner_engine.begin() as connection:
        if owner.kind == OwnerKind.USER:
            await _list_if_blocked(connection, owner.owner_id, now, blocked_key)
        attachment_ids = await delete_owner_rows(connection, owner)
        await delete_owner_metadata(connection, owner, now)
        await connection.execute(delete(pending_deletions).where(rows_of(pending_deletions, owner)))
    for attachment_id in attachment_ids:
        try:
            await asyncio.to_thread(files.delete, attachment_id)
        except OSError as error:
            # The rows are gone and the key with them, so what's left can't be read; a
            # failed removal mustn't stop the run before it lists and alerts this owner.
            logger.warning("a deleted owner's file stayed on disk: %s", type(error).__name__)
