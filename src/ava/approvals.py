"""Newcomers and Arthur's approval (D21, D23).

A person arriving from Telegram becomes a user straight away, but a pending
one: the gates refuse them (`awaiting_approval`) until Arthur approves, so
Ava answers nothing and stores nothing of theirs. Their Telegram name is
kept in approval_requests only so Arthur can recognise them, and deleted
the moment he decides. New businesses and members joining one wait for him
the same way (businesses.py). Arthur decides in the web app's admin console
or with `ava approvals`; he, and only he, is told when someone is waiting.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import case, delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.tables import approval_requests, businesses, join_requests, memberships, users
from ava.metadata.vocabulary import ApprovalStatus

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
    is_new: bool  # True only the first time: the moment to tell Arthur


@dataclass(frozen=True)
class PendingApproval:
    user_id: uuid.UUID
    display_name: str
    username: str | None
    requested_at: datetime


@dataclass(frozen=True)
class PendingBusiness:
    business_id: uuid.UUID
    name: str
    requested_at: datetime


@dataclass(frozen=True)
class PendingMember:
    user_id: uuid.UUID
    business_id: uuid.UUID
    business_name: str
    display_name: str
    username: str | None
    requested_at: datetime


@dataclass(frozen=True)
class AllPending:
    users: list[PendingApproval]
    businesses: list[PendingBusiness]
    members: list[PendingMember]


async def register_telegram_user(
    connection: AsyncConnection, person: TelegramPerson, now: datetime
) -> Registration:
    """The user for this Telegram account; a new account becomes a pending user."""
    inserted = await _add_pending(connection, person, now)
    # Telegram names change; every message refreshes the one shown back on the web (D36).
    # A declined person keeps no name.
    row = (
        await connection.execute(
            update(users)
            .where(users.c.telegram_user_id == person.telegram_user_id)
            .values(
                display_name=_unless_declined(person.display_name),
                username=_unless_declined(person.username),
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


async def _add_pending(
    connection: AsyncConnection, person: TelegramPerson, now: datetime
) -> uuid.UUID | None:
    """A new account's user id, now pending and asking for approval; None if it was known."""
    inserted = await connection.scalar(
        insert(users)
        .values(
            user_id=uuid.uuid4(),
            telegram_user_id=person.telegram_user_id,
            approval_status=ApprovalStatus.PENDING,
            time_zone=DEFAULT_TIME_ZONE,
            created_at=now,
            display_name=person.display_name,
            username=person.username,
        )
        .on_conflict_do_nothing(index_elements=[users.c.telegram_user_id])
        .returning(users.c.user_id)
    )
    if inserted is not None:
        await connection.execute(
            approval_requests.insert().values(
                user_id=inserted,
                display_name=person.display_name,
                username=person.username,
                requested_at=now,
            )
        )
    return inserted


def _unless_declined(value: str | None) -> Any:
    return case((users.c.approval_status == ApprovalStatus.DECLINED, None), else_=value)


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


async def list_pending(connection: AsyncConnection) -> list[PendingApproval]:
    result = await connection.execute(
        select(
            approval_requests.c.user_id,
            approval_requests.c.display_name,
            approval_requests.c.username,
            approval_requests.c.requested_at,
        ).order_by(approval_requests.c.requested_at)
    )
    return [PendingApproval(*row) for row in result.all()]


async def decide(connection: AsyncConnection, user_id: uuid.UUID, approve: bool) -> bool:
    """Approves or declines a pending user; False if none was pending. The approval queue
    forgets their name either way, and a declined user keeps none at all (D36)."""
    status = ApprovalStatus.APPROVED if approve else ApprovalStatus.DECLINED
    forget = {} if approve else {"display_name": None, "username": None}
    changed = await connection.execute(
        update(users)
        .where(users.c.user_id == user_id, users.c.approval_status == ApprovalStatus.PENDING)
        .values(approval_status=status, **forget)
    )
    await connection.execute(
        delete(approval_requests).where(approval_requests.c.user_id == user_id)
    )
    if not approve and changed.rowcount > 0:
        # A newcomer who came through a business's invite also waits there, under their
        # name: declined, they keep no name anywhere, and nobody sees them waiting.
        await connection.execute(delete(join_requests).where(join_requests.c.user_id == user_id))
    return changed.rowcount > 0


async def list_all_pending(connection: AsyncConnection) -> AllPending:
    """Everything waiting for Arthur: newcomers, new businesses, members joining (D23)."""
    pending_businesses = await connection.execute(
        select(businesses.c.business_id, businesses.c.name, businesses.c.created_at)
        .where(businesses.c.approval_status == ApprovalStatus.PENDING)
        .order_by(businesses.c.created_at)
    )
    pending_members = await connection.execute(
        select(
            join_requests.c.user_id,
            join_requests.c.business_id,
            businesses.c.name,
            join_requests.c.display_name,
            join_requests.c.username,
            join_requests.c.requested_at,
        )
        .join(businesses, businesses.c.business_id == join_requests.c.business_id)
        .order_by(join_requests.c.requested_at)
    )
    return AllPending(
        users=await list_pending(connection),
        businesses=[
            PendingBusiness(row.business_id, row.name or "", row.created_at)
            for row in pending_businesses.all()
        ],
        members=[
            PendingMember(row[0], row[1], row[2] or "", row[3], row[4], row[5])
            for row in pending_members.all()
        ],
    )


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
