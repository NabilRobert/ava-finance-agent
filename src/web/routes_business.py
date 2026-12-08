"""Businesses and the admin console (D23).

GET  /api/businesses                                  the person's businesses
POST /api/businesses                                  make one (the admin only, for now)
POST /api/businesses/{id}/invites                     an invite link to share
GET  /api/admin/activity                              what Ava did (admin only, D33)
GET  /api/admin/people                                everyone approved (admin only)
GET  /api/admin/approvals                             everything waiting (admin only)
POST /api/admin/approvals/users/{user_id}             decide a newcomer (admin only)
POST /api/admin/approvals/businesses/{business_id}    decide a business (admin only)
POST /api/admin/approvals/members/{business_id}/{user_id}   decide a member (admin only)

The admin is the one Telegram id in the server's settings; the admin key
goes to Ava only on their requests.
"""

import uuid
from typing import Annotated, Any

import httpx
from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from bot.replies import BUSINESS_NOTICE
from web.sessions import Change, Person, admin_only
from web.state import WebState, forwarded, web_state

router = APIRouter()
FORBIDDEN = 403
INVITE_LINK = "https://t.me/{bot}?start=join_{token}"


class NewBusiness(BaseModel):
    name: str = Field(min_length=1, max_length=100)


class Decision(BaseModel):
    approve: bool


@router.get("/api/businesses")
async def my_businesses(request: Request, person: Person) -> JSONResponse:
    params = {"user_id": person.user_id}
    return forwarded(await web_state(request).ava.call("GET", "/v1/businesses", params=params))


@router.post("/api/businesses")
async def new_business(request: Request, person: Change, body: NewBusiness) -> JSONResponse:
    # The admin alone makes businesses for now (D23 addendum, 2026-12-08); others join one
    # through an owner's invite link. Checked here, not only hidden on the page.
    if not person.is_admin:
        raise HTTPException(
            status_code=FORBIDDEN, detail="only the admin can create a business for now"
        )
    state = web_state(request)
    ava_body = {"user_id": person.user_id, "name": body.name}
    response = await state.ava.call("POST", "/v1/businesses", body=ava_body)
    if response.is_success:
        await state.notify_admin(BUSINESS_NOTICE)
    return forwarded(response)


@router.post("/api/businesses/{business_id}/invites")
async def new_invite(request: Request, person: Change, business_id: uuid.UUID) -> JSONResponse:
    state = web_state(request)
    path = f"/v1/businesses/{business_id}/invites"
    response = await state.ava.call("POST", path, body={"user_id": person.user_id})
    if not response.is_success:
        return forwarded(response)
    bot = state.settings.require(state.settings.telegram_bot_username, "TELEGRAM_BOT_USERNAME")
    return JSONResponse({"link": INVITE_LINK.format(bot=bot, token=response.json()["token"])})


def admin_headers(state: WebState) -> dict[str, str]:
    return {"X-Admin-Key": state.settings.require(state.settings.admin_key, "AVA_ADMIN_KEY")}


class ActivityFilter(BaseModel):
    hours: int = Field(default=24, ge=1, le=24 * 7)
    limit: int = Field(default=50, ge=1, le=200)
    kind: str | None = None
    only_problems: bool = False
    user_id: uuid.UUID | None = None  # one person's requests
    request_id: uuid.UUID | None = None  # one request by its id, for chasing a bug
    category: str | None = Field(default=None, max_length=40)  # Ava checks it again


@router.get("/api/admin/activity")
async def activity(
    request: Request, person: Person, activity_filter: Annotated[ActivityFilter, Query()]
) -> JSONResponse:
    """What Ava did (D33), for the admin only, with where to open each request's trace."""
    admin_only(person)
    state = web_state(request)
    # The admin's own id: Yosan shows the admin's own requests in full, everyone else's not.
    params = {**activity_filter.model_dump(exclude_none=True), "viewer_user_id": person.user_id}
    headers = admin_headers(state)
    response = await state.ava.call(
        "GET", "/v1/admin/activity", params=params, extra_headers=headers
    )
    if not response.is_success:
        return forwarded(response)
    return JSONResponse({**response.json(), "traces_url": state.settings.traces_url})


@router.get("/api/admin/people")
async def approved(request: Request, person: Person) -> JSONResponse:
    """Everyone the admin approved; only the admin's own name shows (src/ava/people_list.py)."""
    admin_only(person)
    state = web_state(request)
    params = {"viewer_user_id": person.user_id}
    response = await state.ava.call(
        "GET", "/v1/admin/people", params=params, extra_headers=admin_headers(state)
    )
    return forwarded(response)


@router.get("/api/admin/approvals")
async def waiting(request: Request, person: Person) -> JSONResponse:
    admin_only(person)
    state = web_state(request)
    path = "/v1/admin/approvals"
    return forwarded(await state.ava.call("GET", path, extra_headers=admin_headers(state)))


async def _decide(request: Request, path: str, decision: Decision) -> httpx.Response:
    state = web_state(request)
    return await state.ava.call(
        "POST",
        f"/v1/admin/approvals/{path}",
        body=decision.model_dump(),
        extra_headers=admin_headers(state),
    )


@router.post("/api/admin/approvals/users/{user_id}")
async def decide_user(
    request: Request, person: Change, user_id: uuid.UUID, decision: Decision
) -> JSONResponse:
    admin_only(person)
    answer = await _decide(request, f"users/{user_id}", decision)
    if decision.approve and answer.is_success:
        await _start_setup(web_state(request), answer.json())
    return forwarded(answer)


async def _start_setup(state: WebState, approval: dict[str, Any]) -> None:
    """The person just let in gets the first setup on Telegram at once (D43)."""
    telegram_user_id = approval.get("telegram_user_id")
    if isinstance(telegram_user_id, int):
        await state.start_setup(telegram_user_id, approval.get("language"))


@router.post("/api/admin/approvals/businesses/{business_id}")
async def decide_business(
    request: Request, person: Change, business_id: uuid.UUID, decision: Decision
) -> JSONResponse:
    admin_only(person)
    return forwarded(await _decide(request, f"businesses/{business_id}", decision))


@router.post("/api/admin/approvals/members/{business_id}/{user_id}")
async def decide_member(
    request: Request, person: Change, business_id: uuid.UUID, user_id: uuid.UUID, decision: Decision
) -> JSONResponse:
    admin_only(person)
    return forwarded(await _decide(request, f"members/{business_id}/{user_id}", decision))
