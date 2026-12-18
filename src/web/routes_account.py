"""Signing in with Telegram, who is signed in, signing out, and deleting one's data.

POST   /api/login     Telegram's widget data → a session (D21); newcomers accept (D35)
POST   /api/login/link  a one-time link from the bot's /web → a session (D30)
POST   /api/login/link/preview  whose name a link shows, without spending it (D36)
GET    /api/me        who is signed in (their name too), their status, the agreement, the CSRF token
POST   /api/logout    end the session
POST   /api/home-currency  change the currency plain amounts are read in (D39)
GET    /api/daily-summary  whether the daily summary comes, and when (D42)
POST   /api/daily-summary  turn it on or off, or change its time
POST   /api/setup     the first setup's answers, or none to skip it (D43)
GET    /api/daily-summary/preview  today so far, as the bot would send it
POST   /api/deletion  delete my data (after the 3-day grace period)
DELETE /api/deletion  undo that
"""

from datetime import UTC, datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Body, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from bot.daily_summary import summary_message
from bot.replies import LINES
from web.login import LoginRefusedError, verify_login
from web.routes_agreement import unaccepted_newcomer
from web.sessions import (
    Change,
    LoginChange,
    Person,
    drop_expired_session,
    from_ava_page,
    start_newcomer_session,
    start_session,
)
from web.state import forwarded, web_state

router = APIRouter()
MAX_SIGNIN_TOKEN_LENGTH = 64  # Ava's tokens are 32 characters
NOT_FOUND = 404
OK = 200
DEFAULT_CURRENCY = "IDR"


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
    if registered.user_id is None:
        # D35: nothing is kept until they accept; their login waits in the cookie alone.
        csrf_token = start_newcomer_session(request, person)
        return {"status": registered.status, "csrf_token": csrf_token}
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
    """Ava's current answer for the session's Telegram id, or None after a deletion.

    A newcomer who hasn't accepted the agreement is answered from their cookie (D35);
    once Ava knows them (they accepted here or on the bot), the session gets their id.
    """
    drop_expired_session(request)
    telegram_user_id = request.session.get("telegram_user_id")
    if not isinstance(telegram_user_id, int):
        return None
    response = await web_state(request).ava.call("GET", f"/v1/people/telegram/{telegram_user_id}")
    if response.status_code == NOT_FOUND:
        if "user_id" not in request.session:
            return unaccepted_newcomer(request)
        request.session.clear()
        return None
    response.raise_for_status()
    person = response.json()
    request.session["user_id"] = person["user_id"]
    return person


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
        "needs_agreement": person["needs_agreement"],
        "needs_setup": person.get("needs_setup", False),
        "language": person.get("chosen_language"),
        "display_name": person.get("display_name"),
        "username": person.get("username"),
        "home_currency": await _home_currency(request, person),
        "delete_after": await _pending_deletion(request, person),
        "is_admin": settings.admin_telegram_id == telegram_user_id,
        "csrf_token": request.session["csrf_token"],
        **bot,
    }


async def _home_currency(request: Request, person: dict[str, Any]) -> str:
    """Rupiah until Ava knows the person: a newcomer who hasn't accepted has no row yet."""
    user_id = person.get("user_id")
    if user_id is None:
        return DEFAULT_CURRENCY
    response = await web_state(request).ava.call("GET", f"/v1/people/{user_id}/home-currency")
    return response.json()["home_currency"] if response.is_success else DEFAULT_CURRENCY


async def _pending_deletion(request: Request, person: dict[str, Any]) -> str | None:
    """When the person's asked-for deletion takes effect, so Account can offer the undo."""
    user_id = person.get("user_id")
    if user_id is None:
        return None
    response = await web_state(request).ava.call("GET", f"/v1/deletions/user/{user_id}")
    return response.json()["delete_after"] if response.is_success else None


class SetupBody(BaseModel):
    """Every value is one of a few, picked with buttons; the time is checked by Ava."""

    language: Literal["en", "id", "ja"] | None = None
    home_currency: Literal["IDR", "JPY"] | None = None
    summary_at: str | None = Field(default=None, max_length=5)  # "21:30"
    is_summary_enabled: bool | None = None
    time_zone: Literal["WIB", "WITA", "WIT", "JST"] | None = None


@router.post("/api/setup")
async def save_setup(request: Request, person: Change, body: SetupBody) -> JSONResponse:
    path = f"/v1/people/{person.user_id}/setup"
    answers = body.model_dump(exclude_none=True)
    return forwarded(await web_state(request).ava.call("PUT", path, body=answers))


class HomeCurrencyBody(BaseModel):
    home_currency: str  # IDR or JPY; Ava checks it


@router.post("/api/home-currency")
async def change_home_currency(
    request: Request, person: Change, body: HomeCurrencyBody
) -> JSONResponse:
    path = f"/v1/people/{person.user_id}/home-currency"
    return forwarded(await web_state(request).ava.call("PUT", path, body=body.model_dump()))


@router.get("/api/daily-summary")
async def daily_summary(request: Request, person: Person) -> JSONResponse:
    path = f"/v1/people/{person.user_id}/daily-summary"
    return forwarded(await web_state(request).ava.call("GET", path))


@router.get("/api/daily-summary/preview")
async def daily_summary_preview(request: Request, person: Person) -> JSONResponse:
    """The bot's own template, in the language the bot would send it in, so the preview is
    exactly the message (without Telegram's bold)."""
    path = f"/v1/people/{person.user_id}/daily-summary/preview"
    answer = await web_state(request).ava.call("GET", path)
    if answer.status_code != OK:
        return forwarded(answer)
    summary = answer.json()
    lines = LINES.get(summary["language"] or "en", LINES["en"])
    text, _entities = summary_message(summary, lines).render()
    return JSONResponse({"text": text})


class DailySummaryBody(BaseModel):
    is_enabled: bool | None = None
    at: str | None = Field(default=None, max_length=5)  # "21:30"; Ava checks it


@router.post("/api/daily-summary")
async def change_daily_summary(
    request: Request, person: Change, body: DailySummaryBody
) -> JSONResponse:
    path = f"/v1/people/{person.user_id}/daily-summary"
    changes = body.model_dump(exclude_none=True)
    return forwarded(await web_state(request).ava.call("PUT", path, body=changes))


@router.post("/api/logout")
async def logout(request: Request, _telegram_user_id: LoginChange) -> dict[str, str]:
    """Also for a newcomer who declines the agreement: their cookie was all there was."""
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
