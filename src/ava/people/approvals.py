"""Newcomers, the admin's Block, and the businesses that still wait for the admin (D21, D23,
amended by open sign-up in 2.2).

Personal use is open: a person arriving from Telegram becomes an approved user the moment
they accept the agreement (they already have a chat). The admin is told, as information,
and can Block someone for abuse: the account shuts, its web sessions end, its name is
forgotten (D36), and its data is deleted a week later unless the admin unblocks it (D91).
`pending` on a person now means only a web sign-up that hasn't connected a chat yet. A
new business still waits for the admin, and a member joining one waits for that
business's owner (businesses.py).
"""

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import ColumnElement, case, delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.tables import businesses, join_requests, memberships, pending_deletions, users
from ava.deletion.owners import BLOCK_GRACE, cancel_deletion, request_deletion
from ava.metadata.records import Owner
from ava.metadata.vocabulary import ApprovalStatus, DeletionRequester, OwnerKind
from ava.payments.kept_payments import name_stays

# Telegram doesn't say where someone is. Ava reads rupiah, so its people start on
# Jakarta time; otherwise "today" would be yesterday before 07:00 there.
DEFAULT_TIME_ZONE = "Asia/Jakarta"


@dataclass(frozen=True)
class TelegramPerson:
    telegram_user_id: int
    display_name: str
    username: str | None
    language: str | None = None  # None leaves the kept one (D42)


@dataclass(frozen=True)
class KnownPerson:
    """A Telegram account's user, their status, and the name Telegram last gave (D36)."""

    user_id: uuid.UUID
    status: ApprovalStatus
    display_name: str | None
    username: str | None


@dataclass(frozen=True)
class Registration:
    user_id: uuid.UUID
    status: ApprovalStatus
    is_new: bool  # True only the first time: the moment to tell the admin


@dataclass(frozen=True)
class PendingBusiness:
    business_id: uuid.UUID
    name: str
    requested_at: datetime


async def register_telegram_user(
    connection: AsyncConnection, person: TelegramPerson, now: datetime
) -> Registration:
    """The user for this Telegram account; a new account is let in at once (open sign-up)."""
    inserted = await _add_person(connection, person, now)
    # Telegram names change; every message refreshes the one shown back on the web (D36).
    # A blocked person's stay as the Block left them: none, or a payer's own (D145).
    row = (
        await connection.execute(
            update(users)
            .where(users.c.telegram_user_id == person.telegram_user_id)
            .values(
                display_name=_unless_declined(users.c.display_name, person.display_name),
                username=_unless_declined(users.c.username, person.username),
                # A language chosen in the setup (D43) wins over Telegram's code.
                language=case(
                    (users.c.language_chosen, users.c.language),
                    else_=func.coalesce(person.language, users.c.language),
                ),
            )
            .returning(users.c.user_id, users.c.approval_status)
        )
    ).one()
    return Registration(row.user_id, ApprovalStatus(row.approval_status), inserted is not None)


async def _add_person(
    connection: AsyncConnection, person: TelegramPerson, now: datetime
) -> uuid.UUID | None:
    """A new account's user id, approved; None if the account was known."""
    return await connection.scalar(
        insert(users)
        .values(
            user_id=uuid.uuid4(),
            telegram_user_id=person.telegram_user_id,
            approval_status=ApprovalStatus.APPROVED,
            time_zone=DEFAULT_TIME_ZONE,
            created_at=now,
            display_name=person.display_name,
            username=person.username,
        )
        .on_conflict_do_nothing(index_elements=[users.c.telegram_user_id])
        .returning(users.c.user_id)
    )


def _unless_declined(
    column: ColumnElement[str | None], value: str | None
) -> ColumnElement[str | None]:
    return case((users.c.approval_status == ApprovalStatus.DECLINED, column), else_=value)


async def find_telegram_user(
    connection: AsyncConnection, telegram_user_id: int
) -> KnownPerson | None:
    """The user for a Telegram account, their status and name, without registering anyone."""
    row = (
        await connection.execute(
            select(
                users.c.user_id, users.c.approval_status, users.c.display_name, users.c.username
            ).where(users.c.telegram_user_id == telegram_user_id)
        )
    ).first()
    if row is None:
        return None
    return KnownPerson(
        row.user_id, ApprovalStatus(row.approval_status), row.display_name, row.username
    )


async def block_person(
    connection: AsyncConnection, user_id: uuid.UUID, now: datetime
) -> datetime | None:
    """The admin's Block, for abuse: the account shuts (`declined`), its web sessions end,
    it keeps no name (D36), and its deletion is due BLOCK_GRACE later (D91; an earlier
    pending deadline is kept). Only a payer's name waits for the deletion, which copies it to
    the records of their payments (D145); their Telegram @username goes at once, as anyone's.
    Returns that deadline; None if there's no such person, or they're already blocked."""
    changed = await connection.execute(
        update(users)
        .where(users.c.user_id == user_id, users.c.approval_status != ApprovalStatus.DECLINED)
        .values(
            approval_status=ApprovalStatus.DECLINED,
            display_name=case((name_stays(users.c.user_id), users.c.display_name), else_=None),
            username=None,
            sessions_valid_after=now,
            frozen_at=None,  # Block shuts the account: a Freeze has nothing left to pause
            frozen_reason=None,
            freeze_notice_due_at=None,  # the pause it told of is over with the account
        )
    )
    if changed.rowcount == 0:
        return None
    # A request to join a business waits under their name: it goes too.
    await connection.execute(delete(join_requests).where(join_requests.c.user_id == user_id))
    owner = _person(user_id)
    return await request_deletion(connection, owner, now, BLOCK_GRACE, DeletionRequester.BLOCK)


async def unblock_person(connection: AsyncConnection, user_id: uuid.UUID) -> bool:
    """The admin's Unblock (D91), while the person still exists: approved again, and the
    deletion the Block scheduled cancelled. One the person or the admin asked for stays
    (bug 74): the admin's has its own Undo, the person's only their /undo. Their name comes
    back the next time they write; the web sessions the Block ended stay ended. False if
    they aren't blocked or are gone.

    The pending row is locked before the person, the order the purge takes them in, so an
    Unblock racing the purge waits for it rather than deadlock (bug 75)."""
    await connection.execute(
        select(pending_deletions.c.owner_id)
        .where(
            pending_deletions.c.owner_kind == OwnerKind.USER,
            pending_deletions.c.owner_id == user_id,
        )
        .with_for_update()
    )
    changed = await connection.execute(
        update(users)
        .where(users.c.user_id == user_id, users.c.approval_status == ApprovalStatus.DECLINED)
        .values(approval_status=ApprovalStatus.APPROVED)
    )
    if changed.rowcount == 0:
        return False
    blocks_own = (DeletionRequester.BLOCK,)
    await cancel_deletion(connection, _person(user_id), blocks_own)  # after: refuses blocked
    return True


def _person(user_id: uuid.UUID) -> Owner:
    return Owner(kind=OwnerKind.USER, owner_id=user_id)


async def count_newcomers(connection: AsyncConnection, since: datetime) -> int:
    """How many accounts opened since then, blocked ones included: the admin's daily count."""
    return await connection.scalar(select(func.count()).where(users.c.created_at >= since)) or 0


async def pending_businesses(connection: AsyncConnection) -> list[PendingBusiness]:
    """The new businesses waiting for the admin (D23), oldest first."""
    result = await connection.execute(
        select(businesses.c.business_id, businesses.c.name, businesses.c.created_at)
        .where(businesses.c.approval_status == ApprovalStatus.PENDING)
        .order_by(businesses.c.created_at)
    )
    return [PendingBusiness(row.business_id, row.name or "", row.created_at) for row in result]


async def decide_business(
    connection: AsyncConnection, business_id: uuid.UUID, approve: bool
) -> bool:
    """Approves or declines a pending business; False if it wasn't pending."""
    status = ApprovalStatus.APPROVED if approve else ApprovalStatus.DECLINED
    changed = await connection.execute(
        update(businesses)
        .where(
            businesses.c.business_id == business_id,
            businesses.c.approval_status == ApprovalStatus.PENDING,
        )
        .values(approval_status=status)
    )
    return changed.rowcount > 0


async def decide_member(
    connection: AsyncConnection, business_id: uuid.UUID, user_id: uuid.UUID, approve: bool
) -> bool:
    """Lets a joining member in, or removes the request; forgets their name either way."""
    is_this_member = (
        memberships.c.user_id == user_id,
        memberships.c.business_id == business_id,
        memberships.c.approval_status == ApprovalStatus.PENDING,
    )
    if approve:
        changed = await connection.execute(
            update(memberships)
            .where(*is_this_member)
            .values(approval_status=ApprovalStatus.APPROVED)
        )
    else:
        changed = await connection.execute(delete(memberships).where(*is_this_member))
    await connection.execute(
        delete(join_requests).where(
            join_requests.c.user_id == user_id, join_requests.c.business_id == business_id
        )
    )
    return changed.rowcount > 0
