"""Signing in with Telegram, who is signed in, signing out, and deleting one's data.

POST   /api/login     Telegram's widget data → a session (D21); newcomers wait (D23)
POST   /api/login/link  a one-time link from the bot's /web → a session (D30)
POST   /api/login/link/preview  whose name a link shows, without spending it (D36)
GET    /api/me        who is signed in (their Telegram name too), their status, the CSRF token
POST   /api/logout    end the session
POST   /api/deletion  delete my data (after the 3-day grace period)
DELETE /api/deletion  undo that
"""

from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Body, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from bot.replies import newcomer_notice
from web.login import LoginRefusedError, verify_login
from web.sessions import Change, from_ava_page, start_session
from web.state import forwarded, web_state

router = APIRouter()
MAX_SIGNIN_TOKEN_LENGTH = 64  # Ava's tokens are 32 characters
NOT_FOUND = 404


@router.post("/api/login", dependencies=[Depends(from_ava_page)])
async def login(request: Request, data: Annotated[dict[str, str | int], Body()]) -> dict[str, str]:
    state = web_state(request)
    bot_token = state.settings.require(state.settings.telegram_bot_token, "TELEGRAM_BOT_TOKEN")
    try:
        person = verify_login(data, bot_token, datetime.now(UTC))
    except LoginRefusedError as refusal:
        raise HTTPException(
            status_code=401, detail=f"Telegram login refused: {refusal.reason}"
        ) from None
    registered = await state.ava.person(
        person.telegram_user_id, person.display_name, person.username
    )
    if registered.is_new:
        await state.notify_admin(
            newcomer_notice(
                person.display_name,
                person.username,
                person.telegram_user_id,
                registered.user_id,
            )
        )
    csrf_token = start_session(request, registered.user_id, person.telegram_user_id)
    return {"status": registered.status, "csrf_token": csrf_token}


class SigninLinkBody(BaseModel):
    token: str = Field(min_length=1, max_length=MAX_SIGNIN_TOKEN_LENGTH)


@router.post("/api/login/link", dependencies=[Depends(from_ava_page)])
async def login_with_link(request: Request, body: SigninLinkBody) -> dict[str, str]:
    """Spends the link's token: the page posts it after a tap, never on opening."""
    state = web_state(request)
    person = await state.ava.redeem_signin(body.token)
    if person is None:
        raise HTTPException(
            status_code=401,
            detail="this sign-in link is used or expired: send /web to the bot for a new one",
        )
    csrf_token = start_session(request, str(person["user_id"]), int(person["telegram_user_id"]))
    return {"status": str(person["status"]), "csrf_token": csrf_token}


@router.post("/api/login/link/preview", dependencies=[Depends(from_ava_page)])
async def preview_link(request: Request, body: SigninLinkBody) -> JSONResponse:
    """ "Masuk sebagai …" before the tap; the token stays unspent (D36)."""
    path = "/v1/signin-links/preview"
    response = await web_state(request).ava.call("POST", path, body={"token": body.token})
    return forwarded(response)


async def _signed_in_person(request: Request) -> dict[str, Any] | None:
    """Ava's current answer for the session's Telegram id, or None after a deletion."""
    telegram_user_id = request.session.get("telegram_user_id")
    if not isinstance(telegram_user_id, int):
        return None
    response = await web_state(request).ava.call("GET", f"/v1/people/telegram/{telegram_user_id}")
    if response.status_code == NOT_FOUND:
        request.session.clear()
        return None
    response.raise_for_status()
    return response.json()


def _bot_id(bot_token: str | None) -> str | None:
    """The bot's public numeric id, the part of the token before the colon.

    The page's Telegram.Login.auth call needs it; the part after the colon is the
    secret and never leaves the server.
    """
    return bot_token.split(":", 1)[0] if bot_token and ":" in bot_token else None


@router.get("/api/me")
async def me(request: Request) -> dict[str, Any]:
    settings = web_state(request).settings
    bot = {
        "bot_username": settings.telegram_bot_username,
        "bot_id": _bot_id(settings.telegram_bot_token),
    }
    person = await _signed_in_person(request)
    if person is None:
        return {"signed_in": False, **bot}
    telegram_user_id = request.session["telegram_user_id"]
    return {
        "signed_in": True,
        "status": person["status"],
        "display_name": person.get("display_name"),
        "username": person.get("username"),
        "is_admin": settings.admin_telegram_id == telegram_user_id,
        "csrf_token": request.session["csrf_token"],
        **bot,
    }


@router.post("/api/logout")
async def logout(request: Request, _person: Change) -> dict[str, str]:
    request.session.clear()
    return {"status": "signed_out"}


@router.post("/api/deletion")
async def delete_my_data(request: Request, person: Change) -> JSONResponse:
    body = {"owner_kind": "user", "owner_id": person.user_id}
    return forwarded(await web_state(request).ava.call("POST", "/v1/deletions", body=body))


@router.delete("/api/deletion")
async def undo_deletion(request: Request, person: Change) -> JSONResponse:
    path = f"/v1/deletions/user/{person.user_id}"
    return forwarded(await web_state(request).ava.call("DELETE", path))
