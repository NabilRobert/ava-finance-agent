"""Ava's routes for the admin's people list and safety tools (src/ava/people/people_list.py, D91).

GET    /v1/admin/people                       everyone approved or blocked, newest first
POST   /v1/admin/people/{user_id}/block       Block: shut the account, delete it 7 days later
POST   /v1/admin/people/{user_id}/unblock     Unblock, while the data still exists
POST   /v1/admin/people/{user_id}/deletion    Delete data for someone who asked (3-day grace)
DELETE /v1/admin/people/{user_id}/deletion    Undo that, unless the person is blocked

Both keys, as on every admin route (src/ava/api/people.py: admin_only). The web and the
bot send `actor_user_id`, the admin's own user id, since only they know who the admin is:
no tool works on the admin's own account. Each action is logged with the person's id only.
"""

import logging
import uuid
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.agreement import CURRENT_VERSION
from ava.api.people import admin_only
from ava.api.shared import state_of
from ava.content.tables import users
from ava.deletion.owners import (
    BLOCK_GRACE,
    GRACE_PERIOD,
    cancel_deletion,
    owner_exists,
    pending_deadline,
    request_deletion,
)
from ava.metadata.records import Owner
from ava.metadata.vocabulary import ApprovalStatus, DeletionRequester, OwnerKind
from ava.people.approvals import block_person, unblock_person
from ava.people.people_list import listed_people

log = logging.getLogger(__name__)
router = APIRouter(prefix="/v1/admin/people", dependencies=[Depends(admin_only)])
OWN_ACCOUNT = "the admin can't block, delete or unblock their own account"
UNBLOCK_INSTEAD = "this person is blocked: Unblock is their way back, not Undo"
PERSON_ASKED = "this person asked to be deleted: only they can undo it"


class AdminAction(BaseModel):
    actor_user_id: uuid.UUID | None = None  # None: an admin with no Yosan account


def _refuse_own_account(user_id: uuid.UUID, action: AdminAction | None) -> None:
    if action is not None and action.actor_user_id == user_id:
        raise HTTPException(status_code=409, detail=OWN_ACCOUNT)


@router.get("")
async def people(
    request: Request, viewer_user_id: Annotated[uuid.UUID | None, Query()] = None
) -> dict[str, Any]:
    """`viewer_user_id`: the admin's own id, whose name may show to them. The newest
    agreement version comes along, so the page can show who still owes it."""
    async with state_of(request).engine.connect() as connection:
        listed = await listed_people(connection, viewer_user_id)
    return {
        "people": listed,
        "newest_version": CURRENT_VERSION,
        # So the page's confirms say how long each grace lasts without a number of their own.
        "grace_days": GRACE_PERIOD.days,
        "block_grace_days": BLOCK_GRACE.days,
    }


@router.post("/{user_id}/block")
async def block(
    request: Request, user_id: uuid.UUID, action: AdminAction | None = None
) -> dict[str, str]:
    """Shuts the account, ends its web sessions, forgets its name, and schedules its
    deletion. Nothing is said to the person, on any chat (D91)."""
    _refuse_own_account(user_id, action)
    async with state_of(request).engine.begin() as connection:
        deadline = await block_person(connection, user_id, datetime.now(UTC))
    if deadline is None:
        raise HTTPException(status_code=404, detail="no such person, or already blocked")
    log.info("the admin blocked %s; deletion due %s", user_id, deadline.isoformat())
    return {"status": "blocked", "delete_after": deadline.isoformat()}


@router.post("/{user_id}/unblock")
async def unblock(
    request: Request, user_id: uuid.UUID, action: AdminAction | None = None
) -> dict[str, str]:
    _refuse_own_account(user_id, action)
    async with state_of(request).engine.begin() as connection:
        if not await unblock_person(connection, user_id):
            raise HTTPException(status_code=404, detail="no blocked person with that id")
    log.info("the admin unblocked %s", user_id)
    return {"status": "unblocked"}


@router.post("/{user_id}/deletion")
async def delete_data(
    request: Request, user_id: uuid.UUID, action: AdminAction | None = None
) -> dict[str, str]:
    """For someone who asked the admin. A blocked person's deletion comes sooner (3 days
    rather than what's left of 7); anyone else gets the usual grace, with Undo."""
    _refuse_own_account(user_id, action)
    owner = Owner(kind=OwnerKind.USER, owner_id=user_id)
    async with state_of(request).engine.begin() as connection:
        if not await owner_exists(connection, owner):
            raise HTTPException(status_code=404, detail="no such person")
        now, admin = datetime.now(UTC), DeletionRequester.ADMIN
        deadline = await request_deletion(connection, owner, now, requested_by=admin)
    log.info("the admin asked to delete %s; due %s", user_id, deadline.isoformat())
    return {"status": "pending", "delete_after": deadline.isoformat()}


@router.delete("/{user_id}/deletion")
async def undo_delete_data(request: Request, user_id: uuid.UUID) -> dict[str, str]:
    owner = Owner(kind=OwnerKind.USER, owner_id=user_id)
    async with state_of(request).engine.begin() as connection:
        status = await connection.scalar(
            select(users.c.approval_status).where(users.c.user_id == user_id)
        )
        if status == ApprovalStatus.DECLINED:
            raise HTTPException(status_code=409, detail=UNBLOCK_INSTEAD)
        if not await cancel_deletion(connection, owner, (DeletionRequester.ADMIN,)):
            await _refuse_their_own_request(connection, owner)
            raise HTTPException(status_code=404, detail="no deletion is pending for this person")
    log.info("the admin undid the deletion of %s", user_id)
    return {"status": "cancelled"}


async def _refuse_their_own_request(connection: AsyncConnection, owner: Owner) -> None:
    """The admin's Undo never cancels a deletion the person asked for (bug 74)."""
    if await pending_deadline(connection, owner) is not None:
        raise HTTPException(status_code=409, detail=PERSON_ASKED)
