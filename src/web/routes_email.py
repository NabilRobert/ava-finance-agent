"""Email sign-in, sign-up and the account's email and password (D74), on the web back end.

POST /api/login/email/code   Turnstile, then Ava mails a code (any address: the never-reveal rule)
POST /api/login/email        the code signs in, or opens a new account
POST /api/login/password     email and password, for people who set one
POST /api/account/email      a signed-in person adds or changes their email, by code
PUT  /api/account/password   set or change the password; other browsers are signed out
POST /api/account/telegram   the one-time t.me link for Connect Telegram (D73)
GET  /api/account/sign-in-ways   the account's email, whether it has a password, its Telegram

Signing in has no CSRF token yet, so those routes need `X-Requested-With: ava` (D22).
Turnstile guards the one route that sends email (and costs the sender's daily quota).
A password change ends every session on Ava's side, this one included, so this browser
gets a fresh session at once and only the others are signed out.
"""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from web.sessions import Change, Person, from_ava_page, start_session
from web.signin_notice import send_signin_notice
from web.state import forwarded, web_state

router = APIRouter()
OK = 200
MAX_EMAIL_TYPED = 320
MAX_PASSWORD_LENGTH = 200
MAX_TURNSTILE_TOKEN = 2048  # Cloudflare's tokens are about 1 KB
LANGUAGE = Field(default="id", pattern="^(id|en|ja)$")
CODE = Field(pattern="^[0-9]{6}$")
TURNSTILE_REFUSED = "the check that you're a person didn't pass: try again"


class CodeRequest(BaseModel):
    email: str = Field(max_length=MAX_EMAIL_TYPED)
    language: str = LANGUAGE
    turnstile_token: str = Field(min_length=1, max_length=MAX_TURNSTILE_TOKEN)


class CodeAnswer(BaseModel):
    email: str = Field(max_length=MAX_EMAIL_TYPED)
    code: str = CODE
    language: str = LANGUAGE


class PasswordSignIn(BaseModel):
    """Behind Turnstile like a code request (bug 63), so guesses can't be scripted."""

    email: str = Field(max_length=MAX_EMAIL_TYPED)
    password: str = Field(min_length=1, max_length=MAX_PASSWORD_LENGTH)
    turnstile_token: str = Field(min_length=1, max_length=MAX_TURNSTILE_TOKEN)


class NewPassword(BaseModel):
    password: str = Field(max_length=MAX_PASSWORD_LENGTH)


def email_signin_on(request: Request) -> None:
    """While EMAIL_SIGNIN_ON is off the email routes don't exist: 404, before the page check,
    the session, Turnstile or any call to Ava (D82). The page hides them too, but "off" has
    to hold for someone calling them directly."""
    if not web_state(request).settings.email_signin_on:
        raise HTTPException(status_code=404)


EMAIL_SIGNIN_ON = Depends(email_signin_on)


def _visitor(request: Request) -> str | None:
    return request.client.host if request.client else None


async def _signed_in(request: Request, answer_body: dict[str, Any]) -> dict[str, Any]:
    """A session for the person Ava just signed in, and the bot's sign-in notice."""
    user_id = str(answer_body["user_id"])
    csrf_token = start_session(
        request, user_id, answer_body["telegram_user_id"], answer_body.get("session_from")
    )
    await send_signin_notice(request, user_id)  # people without Telegram get none
    return {"status": str(answer_body["status"]), "csrf_token": csrf_token}


@router.post("/api/login/email/code", dependencies=[EMAIL_SIGNIN_ON, Depends(from_ava_page)])
async def send_code(request: Request, body: CodeRequest) -> JSONResponse:
    state = web_state(request)
    if not await state.check_turnstile(body.turnstile_token, _visitor(request)):
        raise HTTPException(status_code=403, detail=TURNSTILE_REFUSED)
    code_request = {"email": body.email, "language": body.language}
    return forwarded(await state.ava.call("POST", "/v1/email-codes", body=code_request))


@router.post(
    "/api/login/email", dependencies=[EMAIL_SIGNIN_ON, Depends(from_ava_page)], response_model=None
)
async def sign_in_with_code(request: Request, body: CodeAnswer) -> dict[str, Any] | JSONResponse:
    answer = await web_state(request).ava.call(
        "POST", "/v1/email-codes/redeem", body=body.model_dump()
    )
    if answer.status_code != OK:
        return forwarded(answer)
    person = answer.json()
    return {**await _signed_in(request, person), "is_new": person["is_new"]}


@router.post(
    "/api/login/password",
    dependencies=[EMAIL_SIGNIN_ON, Depends(from_ava_page)],
    response_model=None,
)
async def sign_in_with_password(
    request: Request, body: PasswordSignIn
) -> dict[str, Any] | JSONResponse:
    state = web_state(request)
    if not await state.check_turnstile(body.turnstile_token, _visitor(request)):
        raise HTTPException(status_code=403, detail=TURNSTILE_REFUSED)
    sign_in = body.model_dump(exclude={"turnstile_token"})
    answer = await state.ava.call("POST", "/v1/password-signin", body=sign_in)
    if answer.status_code != OK:
        return forwarded(answer)
    return await _signed_in(request, answer.json())


@router.post("/api/account/email", dependencies=[EMAIL_SIGNIN_ON])
async def add_email(request: Request, body: CodeAnswer, person: Change) -> JSONResponse:
    path = f"/v1/people/{person.user_id}/email"
    return forwarded(await web_state(request).ava.call("POST", path, body=body.model_dump()))


@router.put("/api/account/password", dependencies=[EMAIL_SIGNIN_ON], response_model=None)
async def change_password(
    request: Request, body: NewPassword, person: Change
) -> dict[str, str] | JSONResponse:
    path = f"/v1/people/{person.user_id}/password"
    answer = await web_state(request).ava.call("PUT", path, body=body.model_dump())
    if answer.status_code != OK:
        return forwarded(answer)
    session_from = int(answer.json()["session_from"])
    csrf_token = start_session(request, person.user_id, person.telegram_user_id, session_from)
    return {"status": "changed", "csrf_token": csrf_token}


@router.post("/api/account/telegram", response_model=None)
async def connect_telegram(request: Request, person: Change) -> dict[str, Any] | JSONResponse:
    """The page opens the link; the person confirms in the bot (bot/connect_chat.py), and
    the page sees `has_telegram` turn true in /api/me."""
    state = web_state(request)
    bot = state.settings.require(state.settings.telegram_bot_username, "TELEGRAM_BOT_USERNAME")
    answer = await state.ava.call("POST", f"/v1/people/{person.user_id}/chat-connect")
    if answer.status_code != OK:
        return forwarded(answer)
    token = answer.json()["token"]
    return {"url": f"https://t.me/{bot}?start=connect_{token}", "minutes": answer.json()["minutes"]}


@router.get("/api/account/sign-in-ways", response_model=None)
async def sign_in_ways(request: Request, person: Person) -> dict[str, Any] | JSONResponse:
    """For Account's "Masuk & keamanan" card: the person's own email, shown to them only."""
    answer = await web_state(request).ava.call("GET", f"/v1/people/{person.user_id}/account")
    if answer.status_code != OK:
        return forwarded(answer)
    account = answer.json()
    return {
        "email": account["email"],
        "has_password": account["has_password"],
        "password_min_length": account["password_min_length"],
        "has_telegram": account["telegram_user_id"] is not None,
        "username": account["username"],
    }
