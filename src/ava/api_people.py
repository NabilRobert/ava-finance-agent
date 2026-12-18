"""Ava's routes for businesses and Arthur's approvals (D23).

POST /v1/businesses                                   make a business; it waits for Arthur
GET  /v1/businesses?user_id=                          the businesses a person belongs to
POST /v1/businesses/{business_id}/invites             an owner's invite link token
POST /v1/businesses/join                              someone opened an invite link
GET  /v1/admin/approvals                              everything waiting for Arthur
POST /v1/admin/approvals/users/{user_id}              approve or decline a newcomer
POST /v1/admin/approvals/businesses/{business_id}     ... a new business
POST /v1/admin/approvals/members/{business_id}/{user_id}  ... a member joining

The admin routes need `X-Admin-Key` as well as the caller key. Only the web
back end holds the admin key, and it lets only Arthur's Telegram id use it.
"""

import uuid
from dataclasses import asdict
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from ava.api_shared import AdminKey, CallerKey, refusal_of, require_admin, state_of
from ava.approvals import decide, decide_business, decide_member, list_all_pending
from ava.businesses import Joiner, businesses_of, create_business, create_invite, join_business
from ava.fields import BusinessName, PersonName, Username
from ava.gates import Admission
from ava.setup import reach_of


def admin_only(request: Request, admin_key: AdminKey = None) -> None:
    """The admin's key, on every admin route; the caller's is checked for every route
    (`caller_only`, set by create_app)."""
    require_admin(state_of(request), admin_key)


router = APIRouter()
admin_router = APIRouter(prefix="/v1/admin/approvals", dependencies=[Depends(admin_only)])
# How each outcome of opening an invite link reads over HTTP.
JOIN_STATUS = {"requested": 200, "already_member": 200, "invalid_invite": 404, "unknown_user": 404}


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


@router.post("/v1/businesses", response_model=None)
async def new_business(
    request: Request, body: NewBusinessBody, caller_key: CallerKey = None
) -> dict[str, Any] | JSONResponse:
    state = state_of(request)
    async with state.engine.begin() as connection:
        refusal = await refusal_of(connection, Admission(caller_key, None, body.user_id, None))
        if refusal is not None:
            return refusal
        business_id = await create_business(connection, body.user_id, body.name, datetime.now(UTC))
    return {"business_id": str(business_id), "business_status": "pending"}


@router.get("/v1/businesses", response_model=None)
async def my_businesses(
    request: Request, user_id: Annotated[uuid.UUID, Query()], caller_key: CallerKey = None
) -> dict[str, Any] | JSONResponse:
    state = state_of(request)
    async with state.engine.connect() as connection:
        refusal = await refusal_of(connection, Admission(caller_key, None, user_id, None))
        if refusal is not None:
            return refusal
        return {"businesses": await businesses_of(connection, user_id)}


@router.post("/v1/businesses/{business_id}/invites", response_model=None)
async def new_invite(
    request: Request, business_id: uuid.UUID, body: InviteBody, caller_key: CallerKey = None
) -> dict[str, str] | JSONResponse:
    state = state_of(request)
    async with state.engine.begin() as connection:
        # The owner's own gates first: someone who owes the new agreement, or is waiting
        # to be deleted, brings nobody in (G3, G4).
        refusal = await refusal_of(connection, Admission(caller_key, None, body.user_id, None))
        if refusal is not None:
            return refusal
        token = await create_invite(connection, body.user_id, business_id, datetime.now(UTC))
    if token is None:
        raise HTTPException(
            status_code=403, detail="only the owner of an approved business can invite"
        )
    return {"token": token}


@router.post("/v1/businesses/join")
async def join(request: Request, body: JoinBody) -> JSONResponse:
    state = state_of(request)
    joiner = Joiner(body.user_id, body.display_name, body.username)
    async with state.engine.begin() as connection:
        result = await join_business(connection, joiner, body.token, datetime.now(UTC))
    return JSONResponse(asdict(result), status_code=JOIN_STATUS[result.status])


@admin_router.get("")
async def waiting_for_arthur(request: Request) -> dict[str, list[dict[str, Any]]]:
    state = state_of(request)
    async with state.engine.connect() as connection:
        pending = await list_all_pending(connection)
    return {
        "users": [asdict(person) for person in pending.users],
        "businesses": [asdict(business) for business in pending.businesses],
        "members": [asdict(member) for member in pending.members],
    }


def _decided(changed: bool) -> dict[str, str]:
    if not changed:
        raise HTTPException(status_code=404, detail="nothing like that is waiting for approval")
    return {"status": "decided"}


@admin_router.post("/users/{user_id}")
async def decide_user(
    request: Request, user_id: uuid.UUID, body: DecisionBody
) -> dict[str, object]:
    """An approval also says where to reach the person, so the web can start their setup
    on Telegram at once (D43)."""
    state = state_of(request)
    async with state.engine.begin() as connection:
        decided: dict[str, object] = {**_decided(await decide(connection, user_id, body.approve))}
        if body.approve:
            decided.update(await reach_of(connection, user_id))
    return decided


@admin_router.post("/businesses/{business_id}")
async def decide_new_business(
    request: Request, business_id: uuid.UUID, body: DecisionBody
) -> dict[str, str]:
    state = state_of(request)
    async with state.engine.begin() as connection:
        return _decided(await decide_business(connection, business_id, body.approve))


@admin_router.post("/members/{business_id}/{user_id}")
async def decide_joining_member(
    request: Request, business_id: uuid.UUID, user_id: uuid.UUID, body: DecisionBody
) -> dict[str, str]:
    state = state_of(request)
    async with state.engine.begin() as connection:
        return _decided(await decide_member(connection, business_id, user_id, body.approve))
