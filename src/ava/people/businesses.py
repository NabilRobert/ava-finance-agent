"""Businesses (D23, amended by D79 and D105): made by the admin alone and approved as
made, joined by invite link, and each joiner approved by the business's owner.

- `create_business`: a business with its maker as its owner, at the status the caller
  gives (approved, from the admin's route). One still pending from before D105 works only
  once the admin approves it (G4 checks the business too).
- `create_invite`: the owner of an approved business gets a link token.
  Ava keeps only the token's hash, and the link expires.
- `join_business`: someone who opened the link in Telegram becomes a pending
  member. Their Telegram name is kept only until the owner decides, and the
  result says where to tell the owner.
- `join_requests_of`: who is waiting to join, for the owner's page.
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
from ava.metadata.vocabulary import ApprovalStatus, OwnerKind
from ava.offered_languages import handed_out_language
from ava.request.gates import not_pending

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
    # requested, already_member, invalid_invite or unknown_user; invites_off is set by the API,
    # which knows the plans (plans/invites.py).
    status: str
    is_new: bool = False  # True only when a request was made: the moment to tell the owner
    # Set with a new request, for the owner's notice: the business, and where to reach
    # its owner on Telegram (None when the owner has no Telegram).
    business_id: str | None = None
    business_name: str | None = None
    owner_telegram_id: int | None = None
    owner_language: str | None = None


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


async def create_business(
    connection: AsyncConnection,
    owner_id: uuid.UUID,
    name: str,
    now: datetime,
    approval_status: ApprovalStatus,
) -> uuid.UUID:
    """A business and its owner's membership. The admin's route makes it approved (D105);
    pending is for the approval flow, which still decides businesses made before D105."""
    business_id = uuid.uuid4()
    await connection.execute(
        businesses.insert().values(
            business_id=business_id,
            name=name,
            created_at=now,
            approval_status=approval_status,
        )
    )
    await connection.execute(
        memberships.insert().values(
            user_id=owner_id,
            business_id=business_id,
            role=OWNER,
            approval_status=ApprovalStatus.APPROVED,  # the owner is in; the business has its own
        )
    )
    return business_id


async def create_invite(
    connection: AsyncConnection, user_id: uuid.UUID, business_id: uuid.UUID, now: datetime
) -> str | None:
    """A new invite token, or None unless this person owns this approved business (and
    neither is waiting to be deleted)."""
    if not await owns_approved_business(connection, user_id, business_id):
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


async def owns_approved_business(
    connection: AsyncConnection, user_id: uuid.UUID, business_id: uuid.UUID
) -> bool:
    """Whether this person owns this business, the admin approved it, and neither waits to
    be deleted: who may invite, and who decides on joiners."""
    return bool(
        await connection.scalar(
            select(
                exists().where(
                    memberships.c.user_id == user_id,
                    memberships.c.business_id == business_id,
                    memberships.c.role == OWNER,
                    businesses.c.business_id == memberships.c.business_id,
                    businesses.c.approval_status == ApprovalStatus.APPROVED,
                )
            ).where(
                not_pending(OwnerKind.USER, user_id), not_pending(OwnerKind.BUSINESS, business_id)
            )
        )
    )


async def invited_business(
    connection: AsyncConnection, token: str, now: datetime
) -> uuid.UUID | None:
    """The business a live invite link brings someone into; None for an unknown or expired
    one."""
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
    business_id = await invited_business(connection, token, now)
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
    return await _new_request(connection, business_id)


async def _new_request(connection: AsyncConnection, business_id: uuid.UUID) -> JoinResult:
    """A new join request, with where to tell the business's owner."""
    owner = (
        await connection.execute(
            select(businesses.c.name, users.c.telegram_user_id, handed_out_language())
            .join(memberships, memberships.c.business_id == businesses.c.business_id)
            .join(users, users.c.user_id == memberships.c.user_id)
            .where(businesses.c.business_id == business_id, memberships.c.role == OWNER)
        )
    ).first()
    return JoinResult(
        "requested",
        is_new=True,
        business_id=str(business_id),
        business_name=None if owner is None else owner.name,
        owner_telegram_id=None if owner is None else owner.telegram_user_id,
        owner_language=None if owner is None else owner.language,
    )


async def join_requests_of(
    connection: AsyncConnection, business_id: uuid.UUID
) -> list[dict[str, str | None]]:
    """Who asked to join this business, oldest first: the owner's list of joiners."""
    result = await connection.execute(
        select(
            join_requests.c.user_id,
            join_requests.c.display_name,
            join_requests.c.username,
            join_requests.c.requested_at,
        )
        .where(join_requests.c.business_id == business_id)
        .order_by(join_requests.c.requested_at)
    )
    return [
        {
            "user_id": str(row.user_id),
            "display_name": row.display_name,
            "username": row.username,
            "requested_at": row.requested_at.isoformat(),
        }
        for row in result
    ]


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
