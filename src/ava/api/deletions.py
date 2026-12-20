"""Ava's routes for deleting an owner's data, with a grace period to undo it.

    POST   /v1/deletions                           an owner asks to be deleted
    GET    /v1/deletions/{owner_kind}/{owner_id}   whether one is pending, and until when
    DELETE /v1/deletions/{owner_kind}/{owner_id}   undo it during the grace period

app.py puts this router behind the caller's key with the others; the deletion itself runs
in src/ava/deletion/.
"""

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from ava.api.people_models import (
    DeletionCancelledResponse,
    DeletionRequestedResponse,
    PendingDeletionResponse,
)
from ava.api.shared import state_of
from ava.deletion.owners import cancel_deletion, owner_exists, pending_deadline, request_deletion
from ava.metadata.records import Owner
from ava.metadata.vocabulary import OwnerKind

router = APIRouter()


class DeletionRequest(BaseModel):
    owner_kind: OwnerKind
    owner_id: uuid.UUID


@router.post("/v1/deletions")
async def ask_for_deletion(request: Request, body: DeletionRequest) -> DeletionRequestedResponse:
    state = state_of(request)
    async with state.engine.begin() as connection:
        owner = Owner(kind=body.owner_kind, owner_id=body.owner_id)
        if not await owner_exists(connection, owner):
            raise HTTPException(status_code=404, detail="no such owner to delete")
        deadline = await request_deletion(connection, owner, datetime.now(UTC))
    return DeletionRequestedResponse(status="pending", delete_after=deadline.isoformat())


@router.get("/v1/deletions/{owner_kind}/{owner_id}")
async def pending_deletion(
    request: Request, owner_kind: OwnerKind, owner_id: uuid.UUID
) -> PendingDeletionResponse:
    """The deadline of a pending deletion, or null: the web shows it on Account."""
    state = state_of(request)
    async with state.engine.connect() as connection:
        deadline = await pending_deadline(connection, Owner(kind=owner_kind, owner_id=owner_id))
    return PendingDeletionResponse(delete_after=deadline.isoformat() if deadline else None)


@router.delete("/v1/deletions/{owner_kind}/{owner_id}")
async def undo_deletion(
    request: Request, owner_kind: OwnerKind, owner_id: uuid.UUID
) -> DeletionCancelledResponse:
    state = state_of(request)
    async with state.engine.begin() as connection:
        cancelled = await cancel_deletion(connection, Owner(kind=owner_kind, owner_id=owner_id))
    if not cancelled:
        raise HTTPException(status_code=404, detail="no deletion is pending for this owner")
    return DeletionCancelledResponse(status="cancelled")
