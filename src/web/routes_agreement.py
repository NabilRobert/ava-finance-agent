"""The user agreement on the web (D35): its public text, and accepting it.

GET  /api/agreement?language=id   the current version and its text, for anyone (the /terms page)
POST /api/agreement               accept that version

A Telegram newcomer accepts with the verified login their cookie holds: Ava registers
them and records the acceptance together, and only then is the admin told (D23). Someone
already in Ava (an older version, from before the agreement, or an email sign-up, whose
code opened the account) accepts by user id, so their name and status stay as they are.
An email sign-up's admin notice waits until they connect Telegram (D73).
"""

from typing import Annotated, Final, Literal, TypedDict

import httpx
from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from ava_client import Accepting
from bot.decisions import block_button
from bot.replies import newcomer_notice
from web.sessions import LoginChange
from web.signin_notice import send_signin_notice
from web.state import forwarded, web_state

router = APIRouter()
UNREGISTERED: Final = "unregistered"  # Ava's status for a newcomer who hasn't accepted


class AcceptanceBody(BaseModel):
    version: int = Field(gt=0)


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
    assert telegram_user_id is not None  # checked_login: no user id means a Telegram login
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
