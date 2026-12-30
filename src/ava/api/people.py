"""Ava's routes for businesses, the owner's joiners, and the admin's decisions (D23, 2.2).

POST /v1/businesses                                   the admin makes a business (D105)
GET  /v1/businesses?user_id=                          the businesses a person belongs to
POST /v1/businesses/{business_id}/invites             an owner's invite link token
POST /v1/businesses/join                              someone opened an invite link
GET  /v1/businesses/{business_id}/join-requests?user_id=   who waits to join (owner only)
POST /v1/businesses/{business_id}/members/{member_id}      the owner lets one in, or not
GET  /v1/admin/approvals                              the businesses waiting for the admin
GET  /v1/admin/newcomers?hours=                       how many accounts opened lately
POST /v1/admin/approvals/businesses/{business_id}     approve or decline a new business
GET  /v1/admin/blocked-list                           how many entries the blocked list holds
POST /v1/admin/blocked-list/removals                  remove the entry a typed id matches

The people list and the admin's Block, Unblock and Delete data: src/ava/api/people_list.py.

The admin routes need `X-Admin-Key` as well as the caller key. The web back end and
the bot hold it, and each lets only the admin's Telegram id use it.
"""

import logging
import uuid
from dataclasses import asdict
from datetime import UTC, date, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.api.email import MAX_EMAIL_TYPED
from ava.api.people_models import (
    BusinessesResponse,
    CountResponse,
    DecidedResponse,
    InviteResponse,
    JoinRequestsResponse,
    JoinResponse,
    NewBusinessResponse,
    PendingBusinessesResponse,
    PendingBusinessResponse,
    RemovedResponse,
)
from ava.api.shared import (
    AdminKey,
    CallerKey,
    plans_start_of,
    refusal_of,
    refused_read,
    require_admin,
    state_of,
)
from ava.deletion.blocked_list import blocked_list_key, count_blocked, remove_blocked
from ava.metadata.vocabulary import ApprovalStatus, RefusalReason
from ava.people.approvals import (
    count_newcomers,
    decide_business,
    decide_member,
    pending_businesses,
)
from ava.people.businesses import (
    Joiner,
    JoinResult,
    businesses_of,
    create_business,
    create_invite,
    join_business,
    join_requests_of,
    owns_approved_business,
)
from ava.plans.admission import is_newer_business
from ava.plans.invites import is_invite_closed, with_invites_open
from ava.request.fields import BusinessName, PersonName, Username
from ava.request.gates import Admission, RefusedError


def admin_only(request: Request, admin_key: AdminKey = None) -> None:
    """The admin's key, on every admin route; the caller's is checked for every route
    (`caller_only`, set by create_app)."""
    require_admin(state_of(request), admin_key)


log = logging.getLogger(__name__)
router = APIRouter()
admin_router = APIRouter(prefix="/v1/admin", dependencies=[Depends(admin_only)])
# How each outcome of opening an invite link reads over HTTP.
JOIN_STATUS = {
    "requested": 200,
    "already_member": 200,
    "invalid_invite": 404,
    "unknown_user": 404,
    "invites_off": 403,  # a business made since plans started (D131)
}


class NewBusinessBody(BaseModel):
    user_id: uuid.UUID
    name: BusinessName


class InviteBody(BaseModel):
    user_id: uuid.UUID


class JoinBody(BaseModel):
    user_id: uuid.UUID
    token: str = Field(min_length=1, max_length=64)
    display_name: PersonName
    username: Username | None = None


class DecisionBody(BaseModel):
    approve: bool


class OwnerDecisionBody(DecisionBody):
    user_id: uuid.UUID  # the owner deciding


@router.post(
    "/v1/businesses", response_model=NewBusinessResponse, dependencies=[Depends(admin_only)]
)
async def new_business(
    request: Request, body: NewBusinessBody, caller_key: CallerKey = None
) -> NewBusinessResponse | JSONResponse:
    """Only the admin makes a business (D105, amending D79), so it is approved as it is
    made: asking the admin to approve their own business would be a step with no check."""
    state = state_of(request)
    async with state.engine.begin() as connection:
        refusal = await refusal_of(
            connection,
            Admission(caller_key, None, body.user_id, None),
            "record",
            starts_on=plans_start_of(request),
        )
        if refusal is not None:
            return refusal
        business_id = await create_business(
            connection, body.user_id, body.name, datetime.now(UTC), ApprovalStatus.APPROVED
        )
    return NewBusinessResponse(business_id=str(business_id), business_status="approved")


@router.get("/v1/businesses", response_model=BusinessesResponse)
async def my_businesses(
    request: Request, user_id: Annotated[uuid.UUID, Query()], caller_key: CallerKey = None
) -> BusinessesResponse | JSONResponse:
    state = state_of(request)
    async with state.engine.connect() as connection:
        refusal = await refusal_of(
            connection,
            Admission(caller_key, None, user_id, None),
            "read",
            starts_on=plans_start_of(request),
        )
        if refusal is not None:
            return refusal
        found = await businesses_of(connection, user_id)
        starts_on = state.services.plans_start_on
        shown = await with_invites_open(connection, found, starts_on)
    return BusinessesResponse.model_validate({"businesses": shown})


@router.post("/v1/businesses/{business_id}/invites", response_model=InviteResponse)
async def new_invite(
    request: Request, business_id: uuid.UUID, body: InviteBody, caller_key: CallerKey = None
) -> InviteResponse | JSONResponse:
    state = state_of(request)
    async with state.engine.begin() as connection:
        # The owner's own gates first: someone who owes the new agreement, or is waiting
        # to be deleted, brings nobody in (G3, G4).
        refusal = await refusal_of(
            connection,
            Admission(caller_key, None, body.user_id, None),
            "record",
            starts_on=plans_start_of(request),
        )
        if refusal is not None:
            return refusal
        if await is_newer_business(connection, business_id, state.services.plans_start_on):
            return refused_read(RefusedError(RefusalReason.INVITES_OFF))
        token = await create_invite(connection, body.user_id, business_id, datetime.now(UTC))
    if token is None:
        raise HTTPException(
            status_code=403, detail="only the owner of an approved business can invite"
        )
    return InviteResponse(token=token)


@router.post("/v1/businesses/join", response_model=JoinResponse)
async def join(request: Request, body: JoinBody) -> JSONResponse:
    state = state_of(request)
    joiner = Joiner(body.user_id, body.display_name, body.username)
    now, starts_on = datetime.now(UTC), state.services.plans_start_on
    async with state.engine.begin() as connection:
        if await is_invite_closed(connection, body.token, now, starts_on):
            result = JoinResult("invites_off")
        else:
            result = await join_business(connection, joiner, body.token, now)
    answer = JoinResponse.model_validate(asdict(result))
    return JSONResponse(answer.model_dump(mode="json"), status_code=JOIN_STATUS[answer.status])


async def _owner_may_decide(
    connection: AsyncConnection,
    owner_id: uuid.UUID,
    business_id: uuid.UUID,
    caller_key: str | None,
    starts_on: date | None,
) -> JSONResponse | None:
    """The owner's own gates (G3), then ownership of this approved business."""
    admission = Admission(caller_key, None, owner_id, None)
    refusal = await refusal_of(connection, admission, "record", starts_on=starts_on)
    if refusal is not None:
        return refusal
    if not await owns_approved_business(connection, owner_id, business_id):
        raise HTTPException(
            status_code=403, detail="only the owner of an approved business decides on joiners"
        )
    return None


@router.get("/v1/businesses/{business_id}/join-requests", response_model=JoinRequestsResponse)
async def waiting_to_join(
    request: Request,
    business_id: uuid.UUID,
    user_id: Annotated[uuid.UUID, Query()],
    caller_key: CallerKey = None,
) -> JoinRequestsResponse | JSONResponse:
    state = state_of(request)
    async with state.engine.connect() as connection:
        refusal = await _owner_may_decide(
            connection, user_id, business_id, caller_key, plans_start_of(request)
        )
        if refusal is not None:
            return refusal
        waiting = await join_requests_of(connection, business_id)
    return JoinRequestsResponse.model_validate({"join_requests": waiting})


@router.post("/v1/businesses/{business_id}/members/{member_id}", response_model=DecidedResponse)
async def decide_joiner(
    request: Request,
    business_id: uuid.UUID,
    member_id: uuid.UUID,
    body: OwnerDecisionBody,
    caller_key: CallerKey = None,
) -> DecidedResponse | JSONResponse:
    state = state_of(request)
    async with state.engine.begin() as connection:
        refusal = await _owner_may_decide(
            connection, body.user_id, business_id, caller_key, plans_start_of(request)
        )
        if refusal is not None:
            return refusal
        # A request that came in before plans started can't be let in after (bug 180, D131);
        # a "no" still goes through, so the owner can clear it.
        starts_on = state.services.plans_start_on
        if body.approve and await is_newer_business(connection, business_id, starts_on):
            return refused_read(RefusedError(RefusalReason.INVITES_OFF))
        return _decided(await decide_member(connection, business_id, member_id, body.approve))


@admin_router.get("/approvals")
async def waiting_for_the_admin(request: Request) -> PendingBusinessesResponse:
    state = state_of(request)
    async with state.engine.connect() as connection:
        waiting = await pending_businesses(connection)
    shown = [PendingBusinessResponse.model_validate(asdict(business)) for business in waiting]
    return PendingBusinessesResponse(businesses=shown)


def _decided(changed: bool) -> DecidedResponse:
    if not changed:
        raise HTTPException(status_code=404, detail="nothing like that is waiting for approval")
    return DecidedResponse(status="decided")


@admin_router.get("/newcomers")
async def newcomers(
    request: Request, hours: Annotated[int, Query(ge=1, le=24 * 7)] = 24
) -> CountResponse:
    state = state_of(request)
    since = datetime.now(UTC) - timedelta(hours=hours)
    async with state.engine.connect() as connection:
        return CountResponse(count=await count_newcomers(connection, since))


@admin_router.post("/approvals/businesses/{business_id}")
async def decide_new_business(
    request: Request, business_id: uuid.UUID, body: DecisionBody
) -> DecidedResponse:
    state = state_of(request)
    async with state.engine.begin() as connection:
        return _decided(await decide_business(connection, business_id, body.approve))


class TypedIdentifier(BaseModel):
    """What the admin typed to take someone off the blocked or the free-month list."""

    # A Telegram id, a phone with its country code, a WhatsApp id (D91) or an email (bug 86),
    # so up to an email's cap.
    identifier: str = Field(min_length=1, max_length=MAX_EMAIL_TYPED)


@admin_router.get("/blocked-list")
async def blocked_list(request: Request) -> CountResponse:
    """Only a count: the entries are fingerprints, which name nobody (D91)."""
    async with state_of(request).engine.connect() as connection:
        return CountResponse(count=await count_blocked(connection))


@admin_router.post("/blocked-list/removals")
async def remove_from_blocked_list(request: Request, body: TypedIdentifier) -> RemovedResponse:
    """Lets the account the typed id names sign up again. What was typed is never logged."""
    state = state_of(request)
    key = blocked_list_key(state.keys.master_key)
    async with state.engine.begin() as connection:
        removed = await remove_blocked(connection, key, body.identifier)
    log.info("the admin removed %d blocked-list entries", removed)
    return RemovedResponse(removed=removed)
