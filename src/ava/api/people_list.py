"""Ava's routes for the admin's people list and safety tools (src/ava/people/people_list.py, D91).

GET    /v1/admin/people                       everyone approved or blocked, newest first
POST   /v1/admin/people/{user_id}/block       Block: shut the account, delete it 7 days later
POST   /v1/admin/people/{user_id}/unblock     Unblock, while the data still exists
POST   /v1/admin/people/{user_id}/deletion    Delete data for someone who asked (3-day grace)
DELETE /v1/admin/people/{user_id}/deletion    Undo that, unless the person is blocked
POST   /v1/admin/people/{user_id}/freeze      Freeze, at the person's request (D102)
POST   /v1/admin/people/{user_id}/unfreeze    Unfreeze

Both keys, as on every admin route (src/ava/api/people.py: admin_only). The web and the
bot send `actor_user_id`, the admin's own user id, since only they know who the admin is:
no action that takes it works on the admin's own account (undo takes none: the admin's
own row offers no actions). Each action is logged with the person's id only.
"""

import logging
import uuid
from datetime import UTC, date, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, StringConstraints
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.agreement import REQUIRED_VERSION
from ava.api.people import admin_only
from ava.api.shared import plans_start_of, state_of
from ava.content.tables import FROZEN_REASON_MAX, users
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
from ava.people.freezing import FrozenChange, freeze_person, unfreeze_person
from ava.people.people_list import ListedPerson, ShownStatus, listed_people

log = logging.getLogger(__name__)
router = APIRouter(prefix="/v1/admin/people", dependencies=[Depends(admin_only)])
OWN_ACCOUNT = "the admin can't use these on their own account"
UNBLOCK_INSTEAD = "this person is blocked: Unblock is their way back, not Undo"
PERSON_ASKED = "this person asked to be deleted: only they can undo it"


class AdminAction(BaseModel):
    actor_user_id: uuid.UUID | None = None  # None: an admin with no Yosan account


class FreezeAction(AdminAction):
    # The admin's own words; spaces alone aren't a reason.
    reason: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=FROZEN_REASON_MAX)
    ]


class FrozenResponse(BaseModel):
    """A Freeze or an Unfreeze, and whom the web tells (src/ava/people/freezing.py)."""

    status: Literal["frozen", "unfrozen"]
    telegram_user_id: int | None  # None: no Telegram; they hear it when they next write
    language: str | None  # None: the default language


class ListedPersonResponse(BaseModel):
    """One person on the Admin page's list (src/ava/people/people_list.py: ListedPerson)."""

    user_id: uuid.UUID
    who: str  # the short tag Proses Yosan shows
    joined_at: str  # ISO time, as datetime.isoformat() writes it
    agreement_version: int | None  # None until they accept an agreement
    has_telegram: bool
    is_you: bool
    display_name: str | None  # None when the notice they accepted hides it, or they have none
    username: str | None  # None when hidden, or their Telegram has no @name
    status: ShownStatus
    delete_after: str | None  # ISO time; None while no deletion is pending
    deletion_requested_by: DeletionRequester | None  # the person's own: no Undo (bug 74)
    frozen_at: str | None  # ISO time; None while not frozen (D102)
    is_test_user: bool  # D160: never pays, frozen or deleted for not paying
    # D160: ISO dates, frozen for not paying from, and deleted on, if nothing more is paid.
    # None for a test user, while plans are off, or while nothing ends.
    unpaid_frozen_on: str | None
    unpaid_deleted_on: str | None
    frozen_reason: str | None  # the admin's own words; None while not frozen


class PeopleListResponse(BaseModel):
    """The Admin page's list, with the numbers its notes and confirms show."""

    people: list[ListedPersonResponse]
    # The newest version that needs acceptance: a person below it (or with none) still owes
    # it; a later correction doesn't (D49, bug 117).
    required_version: int
    grace_days: int  # how long an asked-for deletion waits, with Undo
    block_grace_days: int  # how long a blocked person's data waits, with Unblock


class DeletionDueResponse(BaseModel):
    """A Block or an admin's deletion, and when the data goes."""

    status: Literal["blocked", "pending"]
    delete_after: str  # ISO time


class UndoneResponse(BaseModel):
    """An Unblock or an Undo went through."""

    status: Literal["unblocked", "cancelled"]


def _listed_response(person: ListedPerson) -> ListedPersonResponse:
    return ListedPersonResponse(
        user_id=person.user_id,
        who=person.who,
        joined_at=person.joined_at.isoformat(),
        agreement_version=person.agreement_version,
        has_telegram=person.has_telegram,
        is_you=person.is_you,
        display_name=person.display_name,
        username=person.username,
        status=person.status,
        delete_after=None if person.delete_after is None else person.delete_after.isoformat(),
        deletion_requested_by=person.deletion_requested_by,
        frozen_at=None if person.frozen_at is None else person.frozen_at.isoformat(),
        frozen_reason=person.frozen_reason,
        is_test_user=person.is_test_user,
        unpaid_frozen_on=_iso_day(person.unpaid_frozen_on),
        unpaid_deleted_on=_iso_day(person.unpaid_deleted_on),
    )


def _iso_day(day: date | None) -> str | None:
    return None if day is None else day.isoformat()


def refuse_own_account(user_id: uuid.UUID, actor_user_id: uuid.UUID | None) -> None:
    """`actor_user_id`: None for an admin with no Yosan account. Also people_test_user.py's."""
    if actor_user_id == user_id:
        raise HTTPException(status_code=409, detail=OWN_ACCOUNT)


@router.get("", response_model=PeopleListResponse)
async def people(
    request: Request, viewer_user_id: Annotated[uuid.UUID | None, Query()] = None
) -> PeopleListResponse:
    """`viewer_user_id`: the admin's own id, whose name may show to them. The agreement
    version a person must have accepted comes along, so the page can show who still owes it."""
    starts_on, now = plans_start_of(request), datetime.now(UTC)
    async with state_of(request).engine.connect() as connection:
        listed = await listed_people(connection, viewer_user_id, starts_on=starts_on, now=now)
    return PeopleListResponse(
        people=[_listed_response(person) for person in listed],
        required_version=REQUIRED_VERSION,
        # So the page's confirms say how long each grace lasts without a number of their own.
        grace_days=GRACE_PERIOD.days,
        block_grace_days=BLOCK_GRACE.days,
    )


@router.post("/{user_id}/block", response_model=DeletionDueResponse)
async def block(
    request: Request, user_id: uuid.UUID, action: AdminAction | None = None
) -> DeletionDueResponse:
    """Shuts the account, ends its web sessions, forgets its name, and schedules its
    deletion. Nothing is said to the person, on any chat (D91)."""
    refuse_own_account(user_id, None if action is None else action.actor_user_id)
    async with state_of(request).engine.begin() as connection:
        deadline = await block_person(connection, user_id, datetime.now(UTC))
    if deadline is None:
        raise HTTPException(status_code=404, detail="no such person, or already blocked")
    log.info("the admin blocked %s; deletion due %s", user_id, deadline.isoformat())
    return DeletionDueResponse(status="blocked", delete_after=deadline.isoformat())


@router.post("/{user_id}/unblock", response_model=UndoneResponse)
async def unblock(
    request: Request, user_id: uuid.UUID, action: AdminAction | None = None
) -> UndoneResponse:
    refuse_own_account(user_id, None if action is None else action.actor_user_id)
    async with state_of(request).engine.begin() as connection:
        if not await unblock_person(connection, user_id):
            raise HTTPException(status_code=404, detail="no blocked person with that id")
    log.info("the admin unblocked %s", user_id)
    return UndoneResponse(status="unblocked")


@router.post("/{user_id}/deletion", response_model=DeletionDueResponse)
async def delete_data(
    request: Request, user_id: uuid.UUID, action: AdminAction | None = None
) -> DeletionDueResponse:
    """For someone who asked the admin. A blocked person's deletion comes sooner (3 days
    rather than what's left of 7); anyone else gets the usual grace, with Undo."""
    refuse_own_account(user_id, None if action is None else action.actor_user_id)
    owner = Owner(kind=OwnerKind.USER, owner_id=user_id)
    async with state_of(request).engine.begin() as connection:
        if not await owner_exists(connection, owner):
            raise HTTPException(status_code=404, detail="no such person")
        now, admin = datetime.now(UTC), DeletionRequester.ADMIN
        deadline = await request_deletion(connection, owner, now, requested_by=admin)
    log.info("the admin asked to delete %s; due %s", user_id, deadline.isoformat())
    return DeletionDueResponse(status="pending", delete_after=deadline.isoformat())


@router.delete("/{user_id}/deletion", response_model=UndoneResponse)
async def undo_delete_data(request: Request, user_id: uuid.UUID) -> UndoneResponse:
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
    return UndoneResponse(status="cancelled")


async def _refuse_their_own_request(connection: AsyncConnection, owner: Owner) -> None:
    """The admin's Undo never cancels a deletion the person asked for (bug 74)."""
    if await pending_deadline(connection, owner) is not None:
        raise HTTPException(status_code=409, detail=PERSON_ASKED)


def _frozen_response(status: Literal["frozen", "unfrozen"], change: FrozenChange) -> FrozenResponse:
    return FrozenResponse(
        status=status, telegram_user_id=change.telegram_user_id, language=change.language
    )


@router.post("/{user_id}/freeze", response_model=FrozenResponse)
async def freeze(request: Request, user_id: uuid.UUID, action: FreezeAction) -> FrozenResponse:
    """Pauses using the person's data, at their request (D102): nothing new is recorded and
    nothing is answered until Unfreeze; everything they have is kept."""
    refuse_own_account(user_id, action.actor_user_id)
    async with state_of(request).engine.begin() as connection:
        change = await freeze_person(connection, user_id, action.reason, datetime.now(UTC))
    if change is None:
        raise HTTPException(status_code=409, detail="no approved person with that id, or frozen")
    log.info("the admin froze %s", user_id)
    return _frozen_response("frozen", change)


@router.post("/{user_id}/unfreeze", response_model=FrozenResponse)
async def unfreeze(
    request: Request, user_id: uuid.UUID, action: AdminAction | None = None
) -> FrozenResponse:
    """Ends a Freeze: Yosan records and answers for them again, and the reason is forgotten."""
    refuse_own_account(user_id, None if action is None else action.actor_user_id)
    async with state_of(request).engine.begin() as connection:
        change = await unfreeze_person(connection, user_id, datetime.now(UTC))
    if change is None:
        raise HTTPException(status_code=404, detail="no frozen person with that id")
    log.info("the admin unfroze %s", user_id)
    return _frozen_response("unfrozen", change)
