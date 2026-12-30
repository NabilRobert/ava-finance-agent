"""Businesses and the admin console (D23, amended by D78, D79 and D105).

GET  /api/businesses                                  the person's businesses
POST /api/businesses                                  the admin makes one (D105)
POST /api/businesses/{id}/invites                     an invite link to share
GET  /api/businesses/{id}/join-requests               who waits to join (the owner)
POST /api/businesses/{id}/members/{member_id}         let one in, or not (the owner)
GET  /api/admin/activity                              what Ava did (admin only, D33)
GET  /api/admin/activity/history                      a page of it, at any age (admin, D101)
GET  /api/admin/people                                everyone let in or blocked (admin only)
GET  /api/admin/approvals                             new businesses waiting (admin only)
POST /api/admin/approvals/businesses/{business_id}    decide a business (admin only)
POST /api/admin/people/{user_id}/block                Block: deleted 7 days later (admin, D91)
POST /api/admin/people/{user_id}/unblock              Unblock while the data exists (admin)
POST /api/admin/people/{user_id}/deletion             Delete data someone asked for (admin)
DELETE /api/admin/people/{user_id}/deletion           Undo that (admin; not for the blocked)
POST /api/admin/people/{user_id}/test-user            make them a test user (admin, D161)
DELETE /api/admin/people/{user_id}/test-user          end that (admin)
GET  /api/admin/blocked-list                          how many the blocked list holds (admin)
POST /api/admin/blocked-list/removals                 remove the entry a typed id matches
GET  /api/admin/free-month-list                       how many used their free month (admin, D161)
POST /api/admin/free-month-list/removals              let who a typed id names have it again

The admin is the one Telegram id in the server's settings; the admin key
goes to Ava only on their requests. An owner's decisions need no admin key:
Ava checks that the person deciding owns that approved business.
"""

import uuid
from enum import StrEnum
from typing import Annotated

from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse
from pydantic import AwareDatetime, BaseModel, Field

from ava_client.channel import CallerChannel
from web.routes.email import MAX_EMAIL_TYPED
from web.sessions import Change, Person, admin_only
from web.state import WebState, forwarded, web_state

router = APIRouter()
INVITE_LINK = "https://t.me/{bot}?start=join_{token}"


class NewBusiness(BaseModel):
    name: str = Field(min_length=1, max_length=100)


class Decision(BaseModel):
    approve: bool


class SafetyAction(StrEnum):
    """The admin's tools on one person (D91); each names Ava's route."""

    BLOCK = "block"
    UNBLOCK = "unblock"
    DELETION = "deletion"
    TEST_USER = "test-user"


@router.get("/api/businesses")
async def my_businesses(request: Request, person: Person) -> JSONResponse:
    params = {"user_id": person.user_id}
    return forwarded(await web_state(request).ava.call("GET", "/v1/businesses", params=params))


@router.post("/api/businesses")
async def new_business(request: Request, person: Change, body: NewBusiness) -> JSONResponse:
    """Only the admin makes a business, which they own and which works at once (D105,
    amending D79). Ava checks the admin key too, so this isn't the only lock."""
    admin_only(person)
    state = web_state(request)
    ava_body = {"user_id": person.user_id, "name": body.name}
    return forwarded(
        await state.ava.call(
            "POST", "/v1/businesses", body=ava_body, extra_headers=admin_headers(state)
        )
    )


@router.post("/api/businesses/{business_id}/invites")
async def new_invite(request: Request, person: Change, business_id: uuid.UUID) -> JSONResponse:
    state = web_state(request)
    path = f"/v1/businesses/{business_id}/invites"
    response = await state.ava.call("POST", path, body={"user_id": person.user_id})
    if not response.is_success:
        return forwarded(response)
    bot = state.settings.require(state.settings.telegram_bot_username, "TELEGRAM_BOT_USERNAME")
    return JSONResponse({"link": INVITE_LINK.format(bot=bot, token=response.json()["token"])})


@router.get("/api/businesses/{business_id}/join-requests")
async def waiting_to_join(request: Request, person: Person, business_id: uuid.UUID) -> JSONResponse:
    path = f"/v1/businesses/{business_id}/join-requests"
    params = {"user_id": person.user_id}
    return forwarded(await web_state(request).ava.call("GET", path, params=params))


@router.post("/api/businesses/{business_id}/members/{member_id}")
async def decide_joiner(
    request: Request, person: Change, business_id: uuid.UUID, member_id: uuid.UUID, body: Decision
) -> JSONResponse:
    path = f"/v1/businesses/{business_id}/members/{member_id}"
    owner_body = {"approve": body.approve, "user_id": person.user_id}
    return forwarded(await web_state(request).ava.call("POST", path, body=owner_body))


def admin_headers(state: WebState) -> dict[str, str]:
    return {"X-Admin-Key": state.settings.require(state.settings.admin_key, "AVA_ADMIN_KEY")}


class RunFilter(BaseModel):
    """What both activity routes filter by; Ava checks each again. A limit left out is
    left to Ava, so one constant there sizes the page (`ActivityFilter.limit`,
    `HISTORY_PAGE`)."""

    kind: str | None = None
    only_problems: bool = False
    only_ai: bool = False  # questions a model wrote or tried to write (D150)
    user_id: uuid.UUID | None = None  # one person's requests
    request_id: uuid.UUID | None = None  # one request by its id, for chasing a bug
    category: str | None = Field(default=None, max_length=40)
    channel: CallerChannel | None = None  # one channel's requests; None: every channel


class ActivityFilter(RunFilter):
    hours: int = Field(default=24, ge=1, le=24 * 7)
    limit: int | None = Field(default=None, ge=1, le=200)  # None: Ava's own


class HistoryFilter(RunFilter):
    """A page of the run history (D101). The page turns its days into moments on the
    admin's own clock, as it shows the times."""

    limit: int | None = Field(default=None, ge=1, le=200)  # None: Ava's HISTORY_PAGE
    since: AwareDatetime | None = None
    until: AwareDatetime | None = None
    before_at: AwareDatetime | None = None  # the page before's next_cursor
    before_id: uuid.UUID | None = None


async def _activity_from_ava(
    request: Request, person: Person, path: str, run_filter: RunFilter
) -> JSONResponse:
    """Ava's answer, for the admin only, with where to open each request's trace."""
    admin_only(person)
    state = web_state(request)
    # The admin's own id: Yosan shows the admin's own requests in full, everyone else's not.
    params = {
        **run_filter.model_dump(exclude_none=True),
        "viewer_user_id": person.user_id,
    }
    response = await state.ava.call("GET", path, params=params, extra_headers=admin_headers(state))
    if not response.is_success:
        return forwarded(response)
    return JSONResponse({**response.json(), "traces_url": state.settings.traces_url})


@router.get("/api/admin/activity")
async def activity(
    request: Request, person: Person, activity_filter: Annotated[ActivityFilter, Query()]
) -> JSONResponse:
    """What Ava did (D33) over the last day or week."""
    return await _activity_from_ava(request, person, "/v1/admin/activity", activity_filter)


@router.get("/api/admin/activity/history")
async def activity_history(
    request: Request, person: Person, history_filter: Annotated[HistoryFilter, Query()]
) -> JSONResponse:
    """A page of what Ava did, at any age (D101): the Logs page."""
    return await _activity_from_ava(request, person, "/v1/admin/activity/history", history_filter)


@router.get("/api/admin/people")
async def approved(request: Request, person: Person) -> JSONResponse:
    """Everyone the admin approved; only the admin's own name shows
    (src/ava/people/people_list.py)."""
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


@router.post("/api/admin/approvals/businesses/{business_id}")
async def decide_business(
    request: Request, person: Change, business_id: uuid.UUID, decision: Decision
) -> JSONResponse:
    admin_only(person)
    state = web_state(request)
    path = f"/v1/admin/approvals/businesses/{business_id}"
    return forwarded(
        await state.ava.call(
            "POST", path, body=decision.model_dump(), extra_headers=admin_headers(state)
        )
    )


@router.post("/api/admin/people/{user_id}/{action}")
async def act_on_person(
    request: Request, person: Change, user_id: uuid.UUID, action: SafetyAction
) -> JSONResponse:
    """Block (for abuse, D78), Unblock, Delete data (D91) or a test user (D161). The admin's
    own user id goes along, so Ava refuses any of them aimed at the admin's own account."""
    admin_only(person)
    state = web_state(request)
    path = f"/v1/admin/people/{user_id}/{action.value}"
    body = {"actor_user_id": person.user_id}
    return forwarded(
        await state.ava.call("POST", path, body=body, extra_headers=admin_headers(state))
    )


@router.delete("/api/admin/people/{user_id}/deletion")
async def undo_deletion(request: Request, person: Change, user_id: uuid.UUID) -> JSONResponse:
    admin_only(person)
    state = web_state(request)
    path = f"/v1/admin/people/{user_id}/deletion"
    return forwarded(await state.ava.call("DELETE", path, extra_headers=admin_headers(state)))


@router.delete("/api/admin/people/{user_id}/test-user")
async def end_test_user(request: Request, person: Change, user_id: uuid.UUID) -> JSONResponse:
    admin_only(person)
    state = web_state(request)
    path, actor = f"/v1/admin/people/{user_id}/test-user", {"actor_user_id": person.user_id}
    return forwarded(
        await state.ava.call("DELETE", path, params=actor, extra_headers=admin_headers(state))
    )


class TypedIdentifier(BaseModel):
    # An id, a phone or an email, so up to an email's cap; Ava checks it again.
    identifier: str = Field(min_length=1, max_length=MAX_EMAIL_TYPED)


@router.get("/api/admin/blocked-list")
async def blocked_list(request: Request, person: Person) -> JSONResponse:
    """A count only: the entries are fingerprints that name nobody (D91)."""
    admin_only(person)
    state = web_state(request)
    path = "/v1/admin/blocked-list"
    return forwarded(await state.ava.call("GET", path, extra_headers=admin_headers(state)))


@router.post("/api/admin/blocked-list/removals")
async def remove_from_blocked_list(
    request: Request, person: Change, removal: TypedIdentifier
) -> JSONResponse:
    admin_only(person)
    state = web_state(request)
    path = "/v1/admin/blocked-list/removals"
    body = removal.model_dump()
    return forwarded(
        await state.ava.call("POST", path, body=body, extra_headers=admin_headers(state))
    )


@router.get("/api/admin/free-month-list")
async def free_month_list(request: Request, person: Person) -> JSONResponse:
    """A count only, as the blocked list's (D161)."""
    admin_only(person)
    state = web_state(request)
    path = "/v1/admin/free-month-list"
    return forwarded(await state.ava.call("GET", path, extra_headers=admin_headers(state)))


@router.post("/api/admin/free-month-list/removals")
async def give_free_month_again(
    request: Request, person: Change, removal: TypedIdentifier
) -> JSONResponse:
    admin_only(person)
    state = web_state(request)
    path = "/v1/admin/free-month-list/removals"
    body = removal.model_dump()
    return forwarded(
        await state.ava.call("POST", path, body=body, extra_headers=admin_headers(state))
    )
