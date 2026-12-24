"""The user agreement on the web (D35): its public text, and accepting it.

GET  /api/agreement?language=id   the current version and its text, for anyone (the /terms page)
POST /api/agreement               accept that version
DELETE /api/signup                cancel a web sign-up that hasn't connected a chat (bug 111)

A Telegram newcomer accepts with the verified login their cookie holds: Ava registers
them and records the acceptance together, and only then is the admin told (D23). Someone
already in Ava (an older version, or from before the agreement) accepts by user id, so
their name and status stay as they are. A newcomer by email (D94) accepts with the address
their code proved: Ava opens their pending account then, with the acceptance and the
email clause together, and this browser gets a real session. Their admin notice waits
until they connect Telegram (D73), which lets them in. Until then their page can cancel the
sign-up: Ava frees the address and ends its sessions, and this browser signs out.
"""

from typing import Annotated, Final, Literal, TypedDict

import httpx
from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from ava_client import Accepting
from ava_client.email import SignedInResponse
from bot.decisions import block_button
from bot.replies import newcomer_notice
from web.routes.email import STYLE
from web.sessions import SIGNUP_LANGUAGE, Change, LoginChange, proven_email, start_session
from web.signin_notice import send_signin_notice
from web.state import forwarded, web_state

router = APIRouter()
UNREGISTERED: Final = "unregistered"  # Ava's status for a newcomer who hasn't accepted
OK = 200
GONE = 410  # Ava: the proof can't sign into the inbox's account (bug 85)


class AcceptanceBody(BaseModel):
    version: int = Field(gt=0)
    style: str = STYLE  # the page's theme: a web sign-up's welcome email takes it (D99)


class NewcomerJson(TypedDict):
    """A Telegram newcomer who hasn't accepted the agreement, as their cookie knows them."""

    status: Literal["unregistered"]
    needs_agreement: bool  # always true: they haven't accepted
    display_name: str | None  # Telegram's name from their login; None if it gave none
    username: str | None  # None when their Telegram has no @name


def unaccepted_newcomer(request: Request) -> NewcomerJson:
    """What /api/me says of a newcomer who hasn't accepted: their cookie is all there is."""
    return {
        "status": UNREGISTERED,
        "needs_agreement": True,
        "display_name": request.session.get("display_name"),
        "username": request.session.get("username"),
    }


@router.get("/api/agreement")
async def agreement(
    request: Request, language: Annotated[str, Query(pattern="^(id|en|ja)$")] = "id"
) -> JSONResponse:
    """Public: the agreement is read before signing in, and on /terms by anyone."""
    path, params = "/v1/agreement", {"language": language}
    return forwarded(await web_state(request).ava.call("GET", path, params=params))


@router.post("/api/agreement", response_model=None)
async def accept(
    request: Request, body: AcceptanceBody, telegram_user_id: LoginChange
) -> dict[str, str] | JSONResponse:
    state = web_state(request)
    user_id = request.session.get("user_id")
    if isinstance(user_id, str):
        path = f"/v1/people/{user_id}/agreement"
        acceptance = {"version": body.version, "channel": "web"}
        return forwarded(await state.ava.call("POST", path, body=acceptance))
    email = proven_email(request)
    if email is not None:
        return await _sign_up_by_email(request, email, body)
    assert telegram_user_id is not None  # checked_login: else it's a Telegram login
    try:
        person = await state.ava.person(
            telegram_user_id,
            str(request.session.get("display_name")),
            request.session.get("username"),
            accepting=Accepting(body.version, "web"),
        )
    except httpx.HTTPStatusError as refusal:
        return forwarded(refusal.response)  # 409: the agreement changed; the page reloads it
    assert person.user_id is not None  # Ava registers whoever accepts
    if person.is_new:
        name, username = str(request.session["display_name"]), request.session.get("username")
        notice = newcomer_notice(name, username, telegram_user_id, person.user_id)
        await state.notify_admin(notice, block_button(person.user_id))
        # Let in at once (D78), so the first setup starts on Telegram now (D43).
        await state.start_setup(telegram_user_id, None)
    request.session["user_id"] = person.user_id
    await send_signin_notice(request, person.user_id)  # the session is a real one from now
    return {"status": person.status}


async def _sign_up_by_email(
    request: Request, email: str, body: AcceptanceBody
) -> dict[str, str] | JSONResponse:
    """Ava opens the newcomer's pending account (or signs in the one another tab opened since
    the proof), and this browser's session becomes a real one. No sign-in notice: there is
    no chat to send it to until Connect Telegram. The session's start is when the code
    proved the inbox: Ava refuses a proof older than the account or its last "sign out
    everywhere" (410), and this session ends, so the page asks for a new code (bug 85)."""
    sign_up = {
        "email": email,
        "agreement_version": body.version,
        "language": str(request.session.get(SIGNUP_LANGUAGE, "id")),
        "style": body.style,
        "proven_at": request.session["signed_in_at"],  # proven_email checked it is an int
    }
    answer = await web_state(request).ava.call("POST", "/v1/email-signups", body=sign_up)
    if answer.status_code == GONE:
        request.session.clear()
    if answer.status_code != OK:
        return forwarded(answer)  # 409: the agreement changed; the page shows it again
    person: SignedInResponse = answer.json()
    user_id = person["user_id"]
    start_session(request, user_id, person["telegram_user_id"], person["session_from"])
    return {"status": person["status"]}


@router.delete("/api/signup", response_model=None)
async def cancel_signup(request: Request, person: Change) -> dict[str, str] | JSONResponse:
    """Only a sign-up with no chat yet can go (Ava answers 409 for any other, and this
    session stays). Ava has ended its sessions, so this browser's cookie goes too."""
    answer = await web_state(request).ava.call("DELETE", f"/v1/people/{person.user_id}/signup")
    if answer.status_code != OK:
        return forwarded(answer)
    request.session.clear()
    return {"status": "cancelled"}
