"""Newcomers and Arthur's approval (D21, D23).

A person arriving from Telegram becomes a user straight away, but a pending
one: the gates refuse them (`awaiting_approval`) until Arthur approves, so
Ava answers nothing and stores nothing of theirs. Their Telegram name is
kept in approval_requests only so Arthur can recognise them, and deleted
the moment he decides. Arthur decides in the admin console (`ava approvals`
now, the web console in slice 5); the bot tells him, and only him, when
someone is waiting.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.tables import approval_requests, users
from ava.metadata.vocabulary import ApprovalStatus

# Telegram doesn't say where someone is. Ava reads rupiah, so its people start on
# Jakarta time; otherwise "today" would be yesterday before 07:00 there.
DEFAULT_TIME_ZONE = "Asia/Jakarta"


@dataclass(frozen=True)
class TelegramPerson:
    telegram_user_id: int
    display_name: str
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


async def register_telegram_user(
    connection: AsyncConnection, person: TelegramPerson, now: datetime
) -> Registration:
    """The user for this Telegram account; a new account becomes a pending user."""
    inserted = await connection.scalar(
        insert(users)
        .values(
            user_id=uuid.uuid4(),
            telegram_user_id=person.telegram_user_id,
            approval_status=ApprovalStatus.PENDING,
            time_zone=DEFAULT_TIME_ZONE,
            created_at=now,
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
    row = (
        await connection.execute(
            select(users.c.user_id, users.c.approval_status).where(
                users.c.telegram_user_id == person.telegram_user_id
            )
        )
    ).one()
    return Registration(row.user_id, ApprovalStatus(row.approval_status), inserted is not None)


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
    """Approves or declines a pending user and forgets their name; False if none was pending."""
    status = ApprovalStatus.APPROVED if approve else ApprovalStatus.DECLINED
    changed = await connection.execute(
        update(users)
        .where(users.c.user_id == user_id, users.c.approval_status == ApprovalStatus.PENDING)
        .values(approval_status=status)
    )
    await connection.execute(
        delete(approval_requests).where(approval_requests.c.user_id == user_id)
    )
    return changed.rowcount > 0
