"""Businesses and the admin console (D23).

GET  /api/businesses                                  the person's businesses
POST /api/businesses                                  make one; the admin is told
POST /api/businesses/{id}/invites                     an invite link to share
GET  /api/admin/approvals                             everything waiting (admin only)
POST /api/admin/approvals/users/{user_id}             decide a newcomer (admin only)
POST /api/admin/approvals/businesses/{business_id}    decide a business (admin only)
POST /api/admin/approvals/members/{business_id}/{user_id}   decide a member (admin only)

The admin is the one Telegram id in the server's settings; the admin key
goes to Ava only on their requests.
"""

import uuid

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from bot.replies import BUSINESS_NOTICE
from web.sessions import Change, Person, admin_only
from web.state import WebState, forwarded, web_state

router = APIRouter()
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


def _admin_headers(state: WebState) -> dict[str, str]:
    return {"X-Admin-Key": state.settings.require(state.settings.admin_key, "AVA_ADMIN_KEY")}


@router.get("/api/admin/approvals")
async def waiting(request: Request, person: Person) -> JSONResponse:
    admin_only(person)
    state = web_state(request)
    path = "/v1/admin/approvals"
    return forwarded(await state.ava.call("GET", path, extra_headers=_admin_headers(state)))


async def _decide(request: Request, path: str, decision: Decision) -> JSONResponse:
    state = web_state(request)
    response = await state.ava.call(
        "POST",
        f"/v1/admin/approvals/{path}",
        body=decision.model_dump(),
        extra_headers=_admin_headers(state),
    )
    return forwarded(response)


@router.post("/api/admin/approvals/users/{user_id}")
async def decide_user(
    request: Request, person: Change, user_id: uuid.UUID, decision: Decision
) -> JSONResponse:
    admin_only(person)
    return await _decide(request, f"users/{user_id}", decision)


@router.post("/api/admin/approvals/businesses/{business_id}")
async def decide_business(
    request: Request, person: Change, business_id: uuid.UUID, decision: Decision
) -> JSONResponse:
    admin_only(person)
    return await _decide(request, f"businesses/{business_id}", decision)


@router.post("/api/admin/approvals/members/{business_id}/{user_id}")
async def decide_member(
    request: Request, person: Change, business_id: uuid.UUID, user_id: uuid.UUID, decision: Decision
) -> JSONResponse:
    admin_only(person)
    return await _decide(request, f"members/{business_id}/{user_id}", decision)
