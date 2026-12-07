"""Businesses (D23): made on the web, approved by Arthur, joined by invite link.

- `create_business`: a pending business, with its maker as its owner. Nothing
  in it works until Arthur approves it (G4 checks the business too).
- `create_invite`: the owner of an approved business gets a link token.
  Ava keeps only the token's hash, and the link expires.
- `join_business`: someone who opened the link in Telegram becomes a pending
  member. Their Telegram name is kept only until Arthur decides.
- `businesses_of`: the businesses a person belongs to, for the web's switcher.
"""

import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import exists, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.tables import business_invites, businesses, join_requests, memberships, users
from ava.gates import not_pending
from ava.metadata.vocabulary import ApprovalStatus, OwnerKind

INVITE_LIFETIME = timedelta(days=7)
# 24 random bytes are 32 URL-safe characters: unguessable, and with "join_" in front
# still inside Telegram's 64-character limit on a /start link's payload.
INVITE_TOKEN_BYTES = 24
OWNER, MEMBER = "owner", "member"


@dataclass(frozen=True)
class Joiner:
    user_id: uuid.UUID
    display_name: str
    username: str | None


@dataclass(frozen=True)
class JoinResult:
    status: str  # requested, already_member, invalid_invite or unknown_user
    is_new: bool = False  # True only when a request was made: the moment to tell Arthur


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


async def create_business(
    connection: AsyncConnection, owner_id: uuid.UUID, name: str, now: datetime
) -> uuid.UUID:
    business_id = uuid.uuid4()
    await connection.execute(
        businesses.insert().values(
            business_id=business_id,
            name=name,
            created_at=now,
            approval_status=ApprovalStatus.PENDING,
        )
    )
    await connection.execute(
        memberships.insert().values(
            user_id=owner_id,
            business_id=business_id,
            role=OWNER,
            approval_status=ApprovalStatus.APPROVED,  # the business itself waits for Arthur
        )
    )
    return business_id


async def create_invite(
    connection: AsyncConnection, user_id: uuid.UUID, business_id: uuid.UUID, now: datetime
) -> str | None:
    """A new invite token, or None unless this person owns this approved business (and
    neither is waiting to be deleted)."""
    is_owner = await connection.scalar(
        select(
            exists().where(
                memberships.c.user_id == user_id,
                memberships.c.business_id == business_id,
                memberships.c.role == OWNER,
                businesses.c.business_id == memberships.c.business_id,
                businesses.c.approval_status == ApprovalStatus.APPROVED,
            )
        ).where(not_pending(OwnerKind.USER, user_id), not_pending(OwnerKind.BUSINESS, business_id))
    )
    if not is_owner:
        return None
    token = secrets.token_urlsafe(INVITE_TOKEN_BYTES)
    await connection.execute(
        business_invites.insert().values(
            token_hash=token_hash(token),
            business_id=business_id,
            created_by=user_id,
            created_at=now,
            expires_at=now + INVITE_LIFETIME,
        )
    )
    return token


async def _invited_business(
    connection: AsyncConnection, token: str, now: datetime
) -> uuid.UUID | None:
    return await connection.scalar(
        select(business_invites.c.business_id).where(
            business_invites.c.token_hash == token_hash(token),
            business_invites.c.expires_at > now,
            not_pending(OwnerKind.BUSINESS, business_invites.c.business_id),
        )
    )


async def join_business(
    connection: AsyncConnection, joiner: Joiner, token: str, now: datetime
) -> JoinResult:
    status = await connection.scalar(
        select(users.c.approval_status).where(
            users.c.user_id == joiner.user_id, not_pending(OwnerKind.USER, joiner.user_id)
        )
    )
    if status not in (ApprovalStatus.PENDING, ApprovalStatus.APPROVED):
        return JoinResult("unknown_user")
    business_id = await _invited_business(connection, token, now)
    if business_id is None:
        return JoinResult("invalid_invite")
    inserted = await connection.scalar(
        insert(memberships)
        .values(
            user_id=joiner.user_id,
            business_id=business_id,
            role=MEMBER,
            approval_status=ApprovalStatus.PENDING,
        )
        .on_conflict_do_nothing()
        .returning(memberships.c.user_id)
    )
    if inserted is None:
        return JoinResult("already_member")
    await connection.execute(
        join_requests.insert().values(
            user_id=joiner.user_id,
            business_id=business_id,
            display_name=joiner.display_name,
            username=joiner.username,
            requested_at=now,
        )
    )
    return JoinResult("requested", is_new=True)


async def businesses_of(connection: AsyncConnection, user_id: uuid.UUID) -> list[dict[str, str]]:
    result = await connection.execute(
        select(
            businesses.c.business_id,
            businesses.c.name,
            memberships.c.role,
            businesses.c.approval_status.label("business_status"),
            memberships.c.approval_status.label("membership_status"),
        )
        .join(memberships, memberships.c.business_id == businesses.c.business_id)
        .where(memberships.c.user_id == user_id)
        .order_by(businesses.c.name)
    )
    return [
        {
            "business_id": str(row.business_id),
            "name": row.name or "",
            "role": row.role,
            "business_status": str(row.business_status),
            "membership_status": str(row.membership_status),
        }
        for row in result.all()
    ]
