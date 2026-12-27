"""Ava's routes for web sign-in links (D30), both behind the caller key.

POST /v1/people/{user_id}/signin-links   a link token for a person (either chat, on "web")
POST /v1/signin-links/redeem             who a token and its code sign in; once (the web)
POST /v1/signin-links/preview            whose name a token shows, without using it (D36)
POST /v1/people/{user_id}/sessions/end   sign out everywhere (src/ava/signin/web_sessions.py)
GET  /v1/people/{user_id}/reach          where to send a sign-in notice, and in what words
"""

import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from ava.api.email import SignedInResponse, signed_in_response
from ava.api.shared import state_of
from ava.people.setup import reach_of
from ava.request.gates import is_pending_deletion
from ava.signin.email_accounts import has_chat
from ava.signin.signin_notices import queue_signin_notice
from ava.signin.web_sessions import end_sessions
from ava.signin.web_signin import (
    SIGNIN_CODE_DIGITS,
    SIGNIN_LIFETIME,
    SignedInPerson,
    WrongCode,
    create_signin_token,
    preview_signin_token,
    redeem_signin_token,
)

router = APIRouter()
LINK_GONE = "this sign-in link is used or expired: send /web in your chat for a new one"
WRONG_CODE = "that code is wrong: copy the code under the link in your chat"
# A token is 32 characters of URL-safe base64 (24 bytes); anything far longer is not one.
MAX_TOKEN_LENGTH = 64


class PreviewBody(BaseModel):
    token: str = Field(min_length=1, max_length=MAX_TOKEN_LENGTH)


class RedeemBody(PreviewBody):
    code: str = Field(pattern=rf"^[0-9]{{{SIGNIN_CODE_DIGITS}}}$")


class ReachResponse(BaseModel):
    """Where to send a person a sign-in notice on Telegram, and in what words."""

    telegram_user_id: int | None  # None without Telegram, or for no such person
    language: str | None  # None for no such person
    time_zone: str | None  # None for no such person


@router.post("/v1/people/{user_id}/signin-links")
async def new_signin_link(request: Request, user_id: uuid.UUID) -> dict[str, str]:
    """The link's token and the code the chat shows under it; the page needs both. Only for
    someone with a chat, Telegram or WhatsApp (D118), since the link goes nowhere else."""
    state = state_of(request)
    async with state.engine.begin() as connection:
        may_have_link = await has_chat(connection, user_id)
        if not may_have_link or await is_pending_deletion(connection, user_id):
            raise HTTPException(status_code=404, detail="no Ava user with a chat")
        link = await create_signin_token(connection, user_id, datetime.now(UTC))
    return {"token": link.token, "code": link.code}


@router.post("/v1/signin-links/redeem", response_model=SignedInResponse)
async def redeem_signin_link(request: Request, body: RedeemBody) -> SignedInResponse | JSONResponse:
    """A wrong code answers 401 with the tries left; the fifth kills the link (410). A
    WhatsApp-only person's notice is queued in the same transaction (D117)."""
    state = state_of(request)
    now = datetime.now(UTC)
    async with state.engine.begin() as connection:
        person = await redeem_signin_token(connection, body.token, body.code, now)
        if isinstance(person, SignedInPerson):
            await queue_signin_notice(connection, person.user_id, now)
    if person is None:
        raise HTTPException(status_code=410, detail=LINK_GONE)
    if isinstance(person, WrongCode):
        return JSONResponse(
            {"detail": WRONG_CODE, "tries_left": person.tries_left}, status_code=401
        )
    return signed_in_response(person)


@router.post("/v1/signin-links/preview")
async def preview_signin_link(request: Request, body: PreviewBody) -> dict[str, str | int | None]:
    """Whose link it is, and the limits the page shows, so none is typed into the page."""
    state = state_of(request)
    async with state.engine.connect() as connection:
        preview = await preview_signin_token(connection, body.token, datetime.now(UTC))
    if preview is None:
        raise HTTPException(status_code=410, detail=LINK_GONE)
    return {
        "display_name": preview.display_name,
        "username": preview.username,
        "tries_left": preview.tries_left,
        "code_digits": SIGNIN_CODE_DIGITS,
        "minutes": SIGNIN_LIFETIME // timedelta(minutes=1),
    }


@router.post("/v1/people/{user_id}/sessions/end")
async def end_every_session(request: Request, user_id: uuid.UUID) -> dict[str, str]:
    """ "Not me", Account's button, a password change: every web session ends."""
    state = state_of(request)
    now = datetime.now(UTC)
    async with state.engine.begin() as connection:
        if not await end_sessions(connection, user_id, now):
            raise HTTPException(status_code=404, detail="no Ava user with that id")
    return {"ended_at": now.isoformat()}


@router.get("/v1/people/{user_id}/reach", response_model=ReachResponse)
async def reach(request: Request, user_id: uuid.UUID) -> ReachResponse:
    """The person's Telegram id (None without one), language and time zone."""
    state = state_of(request)
    async with state.engine.connect() as connection:
        return ReachResponse(**await reach_of(connection, user_id))
