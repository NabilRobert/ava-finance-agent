"""Deleting an owner, with a grace period (A8, phase 4, section 7).

When the user asks, Ava stops using the owner's data at once: the gates
refuse them, their cached answers are deleted and nothing new is written.
After the 3-day grace period the data is really deleted: files, entries,
memberships, the cache, the Ask threads (D37), the owner's data key (so a file left
on disk can't be read) and the metadata, with a deletion row for the pipeline. Until
then the user can undo it. Backups made before then keep a copy, key included, until
they expire within 7 days; a restore deletes the owner again (D121).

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
from datetime import datetime, timedelta

from sqlalchemy import ColumnElement, case, delete, func, or_, select
from sqlalchemy.dialects.postgresql import Insert, insert
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from ava.ask.answer_cache import forget_answers
from ava.content.tables import (
    businesses,
    pending_deletions,
    users,
)
from ava.database.owner_scope import scope_to
from ava.deletion.blocked_list import MissingBlockedKeyError, list_or_refuse
from ava.deletion.day_counts import deleted_as_asked_today
from ava.deletion.rows import delete_owner_rows, rows_of
from ava.entries.file_store import FileStore
from ava.metadata.records import Owner
from ava.metadata.vocabulary import ApprovalStatus, DeletionRequester, OwnerKind
from ava.metadata.writer import delete_owner_metadata
from ava.payments.kept_payments import keep_payments_of
from ava.payments.proof_files import proof_ids_of, proof_store
from ava.plans.free_month_list import FreeMonthList, keep_free_month_used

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
    upsert = insert(pending_deletions).values(
        owner_kind=owner.kind,
        owner_id=owner.owner_id,
        requested_at=now,
        delete_after=now + grace,
        requested_by=requested_by,
    )
    earlier = func.least(pending_deletions.c.delete_after, upsert.excluded.delete_after)
    await connection.execute(
        upsert.on_conflict_do_update(
            index_elements=[pending_deletions.c.owner_kind, pending_deletions.c.owner_id],
            set_={"delete_after": earlier, "requested_by": _stronger_requester(upsert)},
        )
    )
    deadline = await connection.scalar(
        select(pending_deletions.c.delete_after).where(rows_of(pending_deletions, owner))
    )
    if deadline is None:
        raise LookupError("the pending deletion vanished while it was being created")
    return deadline


def _stronger_requester(upsert: Insert) -> ColumnElement[str]:
    """The person's request outranks the admin's, which outranks a Block's: Unblock cancels
    only a Block's, the admin's Undo only the admin's."""
    either = [pending_deletions.c.requested_by, upsert.excluded.requested_by]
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


@dataclass(frozen=True)
class OwnerFiles:
    """The sealed files a deleted owner leaves on disk, removed once their rows are gone."""

    receipts: list[uuid.UUID]
    proofs: list[uuid.UUID]  # of plan payments (D133); a business has none


@dataclass(frozen=True)
class DeletionRun:
    deleted: list[Owner]
    still_due: int  # owners past their grace period, left for the next day by the cap
    holdings_deleted: int = 0  # people whose holdings alone went the same run (D57)
    waiting_for_key: int = 0  # blocked people kept: no blocked-list key (bug 76)
    unpaid_deleted: int = 0  # accounts deleted for not paying the same run (D160)
    unpaid_waiting: int = 0  # unpaid accounts due but kept: the cap, or the switch is off


async def _due(connection: AsyncConnection, now: datetime) -> list[Owner]:
    """Who is due, in the order the cap takes them (N8, the 14-day promise): what people
    asked for first, then the admin's, then Blocks', each oldest deadline first. A wave of
    Blocks can't push a person's own request past its day plus one."""
    rank = case(
        (pending_deletions.c.requested_by == DeletionRequester.PERSON, 0),
        (pending_deletions.c.requested_by == DeletionRequester.ADMIN, 1),
        else_=2,
    )
    rows = await connection.execute(
        select(pending_deletions.c.owner_kind, pending_deletions.c.owner_id)
        .where(pending_deletions.c.delete_after <= now)
        .order_by(rank, pending_deletions.c.delete_after)
    )
    return [Owner(kind=kind, owner_id=owner_id) for kind, owner_id in rows.all()]


OnDeleted = Callable[[Owner, int], None]  # the owner just deleted, and how many still wait


@dataclass(frozen=True)
class DeletionLists:
    """What a deletion keeps before a person goes. `blocked_key` fingerprints a blocked
    person's chat identifiers (deletion/blocked_list.py); without it a blocked person is kept,
    counted, and the others still go (bug 76). `free_month` keeps the identifiers of someone
    whose free month had begun (D160, plans/free_month_list.py); None keeps nothing."""

    blocked_key: bytes | None = None
    free_month: FreeMonthList | None = None


async def purge_due_deletions(
    owner_engine: AsyncEngine,
    now: datetime,
    files: FileStore,
    on_deleted: OnDeleted | None = None,
    lists: DeletionLists | None = None,
) -> DeletionRun:
    """Deletes the owners whose grace period is over, oldest first, up to the day's cap;
    one transaction each. Needs the owner's login: Ava's own can't delete people.

    `on_deleted` runs right after each deletion commits, so a failure later in the run
    can't leave a committed deletion unannounced. `lists` keep fingerprints before people go:
    see DeletionLists."""
    async with owner_engine.connect() as connection:
        room = max(0, MAX_DELETIONS_PER_DAY - await deleted_as_asked_today(connection, now))
        due = await _due(connection, now)
    deleted: list[Owner] = []
    tried = waiting_for_key = 0
    for owner in due:
        if len(deleted) == room:
            break
        tried += 1
        try:
            if not await delete_owner_if_due(owner_engine, owner, now, files, lists):
                continue  # undone or unblocked since `_due` read it (bug 75)
        except MissingBlockedKeyError:
            waiting_for_key += 1
            continue
        deleted.append(owner)
        if on_deleted is not None:
            on_deleted(owner, max(0, len(due) - room))
    return DeletionRun(deleted, len(due) - tried, waiting_for_key=waiting_for_key)


async def delete_owner_now(
    owner_engine: AsyncEngine,
    owner: Owner,
    now: datetime,
    files: FileStore,
    lists: DeletionLists | None = None,
) -> None:
    """Deletes one owner in one transaction, then their files. No cap, no grace: the
    callers decide (re-applying the list after a restore).

    A blocked person goes on the blocked list in the same transaction (D91), so they are
    never deleted without it. Without the blocked key that would be lost, so it stops."""
    async with owner_engine.begin() as connection:
        left = await delete_owner_in(connection, owner, now, lists or DeletionLists())
    await remove_files(files, left)


async def delete_owner_if_due(
    owner_engine: AsyncEngine,
    owner: Owner,
    now: datetime,
    files: FileStore,
    lists: DeletionLists | None = None,
) -> bool:
    """The daily job's delete: as above, unless the deletion is no longer due (bug 75)."""
    async with owner_engine.begin() as connection:
        if not await _lock_if_still_due(connection, owner, now):
            return False
        left = await delete_owner_in(connection, owner, now, lists or DeletionLists())
    await remove_files(files, left)
    return True


async def delete_owner_in(
    connection: AsyncConnection, owner: Owner, now: datetime, lists: DeletionLists
) -> OwnerFiles:
    """Everything a deletion removes from the database, in the caller's transaction. The
    caller decides that the owner goes, and calls `remove_files` once it commits."""
    proof_ids: list[uuid.UUID] = []
    if owner.kind == OwnerKind.USER:
        proof_ids = await proof_ids_of(connection, owner.owner_id)
        await keep_payments_of(connection, owner.owner_id, now)
        await list_or_refuse(connection, lists.blocked_key, owner.owner_id, now.date())
        await keep_free_month_used(connection, lists.free_month, owner.owner_id, now)
    attachment_ids = await delete_owner_rows(connection, owner)
    await delete_owner_metadata(connection, owner, now)
    await connection.execute(delete(pending_deletions).where(rows_of(pending_deletions, owner)))
    return OwnerFiles(attachment_ids, proof_ids)


async def remove_files(files: FileStore, left: OwnerFiles) -> None:
    proofs = proof_store(files)
    removals = [(files, each) for each in left.receipts] + [(proofs, each) for each in left.proofs]
    for store, file_id in removals:
        try:
            await asyncio.to_thread(store.delete, file_id)
        except OSError as error:
            # The rows are gone and the key with them, so what's left can't be read; a
            # failed removal mustn't stop the run before it lists and alerts this owner.
            logger.warning("a deleted owner's file stayed on disk: %s", type(error).__name__)


async def _lock_if_still_due(connection: AsyncConnection, owner: Owner, due_by: datetime) -> bool:
    """Locks the owner's pending row if it's still there and due (bug 75). An /undo or an
    Unblock between `_due` and here leaves nothing to lock; one after waits for the lock,
    then finds the owner gone. Unblock locks this row first too, so the two never deadlock
    (src/ava/people/approvals.py: unblock_person)."""
    locked = await connection.scalar(
        select(pending_deletions.c.owner_id)
        .where(rows_of(pending_deletions, owner), pending_deletions.c.delete_after <= due_by)
        .with_for_update()
    )
    return locked is not None
