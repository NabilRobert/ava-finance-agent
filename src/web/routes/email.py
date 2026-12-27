"""Email for existing accounts (D74, D92), on the web back end: sign in, and the account's
own email and password. Email opens an account only by web sign-up, with WEB_SIGNUP_ON (D94).

POST   /api/login/email/code     Turnstile, then Ava mails a code if the inbox is on an
                                 account; every address gets the same answer (never-reveal)
POST   /api/login/email          the code signs into the account its inbox is on; with
                                 WEB_SIGNUP_ON, an inbox on none starts a newcomer (D94)
                                 if the page said Create an account, else answers no_account
POST   /api/login/password       email and password, for people who set one
POST   /api/login/password-reset forgot password: the emailed code sets a new password and
                                 signs in; other browsers sign out, the bot says so
POST   /api/account/email/code   Turnstile, then a code to the address the person adds,
                                 once they accepted the email clause
POST   /api/account/email        the code saves the address and records the clause
DELETE /api/account/email        remove the address and the password; other browsers sign out
PUT    /api/account/password     set or change the password; other browsers are signed out
POST   /api/account/telegram     the one-time t.me link for Connect Telegram (D73)
GET    /api/account/sign-in-ways the account's email, password, Telegram and the clause version

Signing in has no CSRF token yet, so those routes need `X-Requested-With: ava` (D22).
Turnstile guards both routes that send email (and cost the sender's daily quota).
A password change or removing the email ends every session on Ava's side, this one
included, so this browser gets a fresh session at once and only the others are signed out.
"""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from ava_client.email import (
    AccountResponse,
    CodeSentResponse,
    ConnectTokenResponse,
    EmailVerifiedResponse,
    NewcomerByEmailResponse,
    PersonStatus,
    SessionsEndedResponse,
    SignedInResponse,
)
from web.sessions import (
    Change,
    Person,
    SignedIn,
    carry_session,
    from_ava_page,
    keep_no_account_email,
    start_email_newcomer_session,
    start_session,
)
from web.signin_notice import send_password_changed_notice, send_signin_notice
from web.state import forwarded, web_state

router = APIRouter()
OK = 200
NOT_FOUND = 404
GONE = 410  # as Ava answers a code for an inbox on no account while sign-up is off
CODE_GONE = "that code is used or expired"
# Only after a right code, so only the inbox's holder learns it (D97's never-reveal holds).
NO_ACCOUNT = {"detail": "no Yosan account uses this email", "reason": "no_account"}
MAX_EMAIL_TYPED = 320
MAX_PASSWORD_LENGTH = 200
MAX_TURNSTILE_TOKEN = 2048  # Cloudflare's tokens are about 1 KB
LANGUAGE = Field(default="id", pattern="^(id|en|ja)$")
# The page's theme, for the code email's look (D96). Ava checks the name and falls back to
# its default, so the web only keeps it short.
STYLE = Field(default="", max_length=16)
CODE = Field(pattern="^[0-9]{6}$")
TURNSTILE_REFUSED = "the check that you're a person didn't pass: try again"


class CodeRequest(BaseModel):
    email: str = Field(max_length=MAX_EMAIL_TYPED)
    language: str = LANGUAGE
    style: str = STYLE
    turnstile_token: str = Field(min_length=1, max_length=MAX_TURNSTILE_TOKEN)


class CodeAnswer(BaseModel):
    email: str = Field(max_length=MAX_EMAIL_TYPED)
    code: str = CODE
    language: str = LANGUAGE


class SignInCodeAnswer(CodeAnswer):
    """The sign-in code, with the way the page is in. Its own class so the reset and
    add-email bodies, which reuse CodeAnswer, don't take a flag that means nothing there."""

    is_sign_up: bool = False  # False is Sign in, the safe default: it never opens an account


class PasswordResetBody(CodeAnswer):
    """Forgot password: the inbox's code and the new password."""

    password: str = Field(max_length=MAX_PASSWORD_LENGTH)


class AddEmailCodeBody(CodeRequest):
    """An address a signed-in person adds, behind Turnstile, with the clause version shown."""

    accepted_notice_version: int  # the email clause's version the page showed (D92)


class AddEmailBody(CodeAnswer):
    """The code that came to the added address, with the clause version shown."""

    accepted_notice_version: int


class SessionStartedResponse(BaseModel):
    """A new session for the person a code, a password or a reset signed in, or for a
    newcomer by email (unregistered, D94), who accepts the agreement next."""

    status: PersonStatus | Literal["unregistered"]
    csrf_token: str


class SessionKeptResponse(BaseModel):
    """Ava ended every session; this browser got a fresh one after the cut-off."""

    status: Literal["changed", "removed"]  # the password changed, or the email was removed
    csrf_token: str


class SignInWaysResponse(BaseModel):
    """Account's "Masuk & keamanan" card: the person's own ways to sign in."""

    email: str | None  # None until they add one
    has_password: bool
    password_min_length: int
    has_telegram: bool
    username: str | None  # None when their Telegram has no @name
    email_notice_version: int  # the email clause shown before adding an email
    can_remove_email: bool  # Telegram or WhatsApp is another way in


class TelegramLinkResponse(BaseModel):
    """Connect Telegram's one-time link, which the page opens (D73)."""

    url: str  # https://t.me/<bot>?start=connect_<token>
    minutes: int  # how long the link works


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


async def _signed_in(request: Request, person: SignedInResponse) -> SessionStartedResponse:
    """A session for the person Ava just signed in, and the bot's sign-in notice."""
    user_id = person["user_id"]
    csrf_token = start_session(request, user_id, person["telegram_user_id"], person["session_from"])
    if person["telegram_user_id"] is not None:  # WhatsApp-only: Ava keeps their notice (D117)
        await send_signin_notice(request, user_id)
    return SessionStartedResponse(status=person["status"], csrf_token=csrf_token)


@router.post("/api/login/email/code", dependencies=[EMAIL_SIGNIN_ON, Depends(from_ava_page)])
async def send_code(request: Request, body: CodeRequest) -> JSONResponse:
    state = web_state(request)
    if not await state.check_turnstile(body.turnstile_token, _visitor(request)):
        raise HTTPException(status_code=403, detail=TURNSTILE_REFUSED)
    code_request = {"email": body.email, "language": body.language, "style": body.style}
    return forwarded(await state.ava.call("POST", "/v1/email-codes", body=code_request))


@router.post(
    "/api/login/email",
    dependencies=[EMAIL_SIGNIN_ON, Depends(from_ava_page)],
    response_model=SessionStartedResponse,
)
async def sign_in_with_code(
    request: Request, body: SignInCodeAnswer
) -> SessionStartedResponse | JSONResponse:
    redeem = body.model_dump(exclude={"is_sign_up"})
    answer = await web_state(request).ava.call("POST", "/v1/email-codes/redeem", body=redeem)
    if answer.status_code != OK:
        return forwarded(answer)
    signed_in: SignedInResponse | NewcomerByEmailResponse = answer.json()
    if signed_in["status"] == "unregistered":
        return _no_account_yet(request, signed_in["email"], body)
    return await _signed_in(request, signed_in)


def _no_account_yet(
    request: Request, email: str, body: SignInCodeAnswer
) -> SessionStartedResponse | JSONResponse:
    """A right code for an inbox on no account. Only Create an account starts a newcomer; on
    Sign in the person meant an account they have, so nothing opens, and the proven address
    is kept for the page's "Create an account" in case they want one after all."""
    if not web_state(request).settings.web_signup_on:  # Ava's switch on, this one off
        return JSONResponse({"detail": CODE_GONE}, status_code=GONE)
    if not body.is_sign_up:
        keep_no_account_email(request, email, body.language)
        return JSONResponse(NO_ACCOUNT, status_code=NOT_FOUND)
    csrf_token = start_email_newcomer_session(request, email, body.language)
    return SessionStartedResponse(status="unregistered", csrf_token=csrf_token)


@router.post(
    "/api/login/password",
    dependencies=[EMAIL_SIGNIN_ON, Depends(from_ava_page)],
    response_model=SessionStartedResponse,
)
async def sign_in_with_password(
    request: Request, body: PasswordSignIn
) -> SessionStartedResponse | JSONResponse:
    state = web_state(request)
    if not await state.check_turnstile(body.turnstile_token, _visitor(request)):
        raise HTTPException(status_code=403, detail=TURNSTILE_REFUSED)
    sign_in = body.model_dump(exclude={"turnstile_token"})
    answer = await state.ava.call("POST", "/v1/password-signin", body=sign_in)
    if answer.status_code != OK:
        return forwarded(answer)
    person: SignedInResponse = answer.json()
    return await _signed_in(request, person)


@router.post(
    "/api/login/password-reset",
    dependencies=[EMAIL_SIGNIN_ON, Depends(from_ava_page)],
    response_model=SessionStartedResponse,
)
async def reset_password(
    request: Request, body: PasswordResetBody
) -> SessionStartedResponse | JSONResponse:
    """No Turnstile here: the code it spends was asked for behind it."""
    answer = await web_state(request).ava.call(
        "POST", "/v1/password-resets", body=body.model_dump()
    )
    if answer.status_code != OK:
        return forwarded(answer)
    person: SignedInResponse = answer.json()
    user_id = person["user_id"]
    csrf_token = start_session(request, user_id, person["telegram_user_id"], person["session_from"])
    await send_password_changed_notice(request, user_id)  # with "Not me"
    return SessionStartedResponse(status=person["status"], csrf_token=csrf_token)


@router.post(
    "/api/account/email/code", dependencies=[EMAIL_SIGNIN_ON], response_model=CodeSentResponse
)
async def send_add_email_code(
    request: Request, body: AddEmailCodeBody, person: Change
) -> JSONResponse:
    state = web_state(request)
    if not await state.check_turnstile(body.turnstile_token, _visitor(request)):
        raise HTTPException(status_code=403, detail=TURNSTILE_REFUSED)
    path = f"/v1/people/{person.user_id}/email-code"
    code_request = body.model_dump(exclude={"turnstile_token"})
    return forwarded(await state.ava.call("POST", path, body=code_request))


@router.post(
    "/api/account/email", dependencies=[EMAIL_SIGNIN_ON], response_model=EmailVerifiedResponse
)
async def add_email(request: Request, body: AddEmailBody, person: Change) -> JSONResponse:
    path = f"/v1/people/{person.user_id}/email"
    return forwarded(await web_state(request).ava.call("POST", path, body=body.model_dump()))


@router.delete(
    "/api/account/email", dependencies=[EMAIL_SIGNIN_ON], response_model=SessionKeptResponse
)
async def remove_email(request: Request, person: Change) -> SessionKeptResponse | JSONResponse:
    answer = await web_state(request).ava.call("DELETE", f"/v1/people/{person.user_id}/email")
    if answer.status_code != OK:
        return forwarded(answer)
    ended: SessionsEndedResponse = answer.json()
    return _kept_signed_in(request, person, ended["session_from"], "removed")


@router.put(
    "/api/account/password", dependencies=[EMAIL_SIGNIN_ON], response_model=SessionKeptResponse
)
async def change_password(
    request: Request, body: NewPassword, person: Change
) -> SessionKeptResponse | JSONResponse:
    path = f"/v1/people/{person.user_id}/password"
    answer = await web_state(request).ava.call("PUT", path, body=body.model_dump())
    if answer.status_code != OK:
        return forwarded(answer)
    ended: SessionsEndedResponse = answer.json()
    kept = _kept_signed_in(request, person, ended["session_from"], "changed")
    await send_password_changed_notice(request, person.user_id)  # with "Not me"
    return kept


def _kept_signed_in(
    request: Request, person: SignedIn, session_from: int, status: Literal["changed", "removed"]
) -> SessionKeptResponse:
    """Ava ended every session; this browser starts a fresh one after the cut-off, and the
    rest of this request's calls to Ava carry it, since Ava now refuses the old one."""
    csrf_token = start_session(request, person.user_id, person.telegram_user_id, session_from)
    carry_session(request)
    return SessionKeptResponse(status=status, csrf_token=csrf_token)


@router.post("/api/account/telegram", response_model=TelegramLinkResponse)
async def connect_telegram(request: Request, person: Change) -> TelegramLinkResponse | JSONResponse:
    """The page opens the link; the person confirms in the bot (bot/connect_chat.py), and
    the page sees `has_telegram` turn true in /api/me."""
    state = web_state(request)
    bot = state.settings.require(state.settings.telegram_bot_username, "TELEGRAM_BOT_USERNAME")
    answer = await state.ava.call("POST", f"/v1/people/{person.user_id}/chat-connect")
    if answer.status_code != OK:
        return forwarded(answer)
    made: ConnectTokenResponse = answer.json()
    url = f"https://t.me/{bot}?start=connect_{made['token']}"
    return TelegramLinkResponse(url=url, minutes=made["minutes"])


@router.get("/api/account/sign-in-ways", response_model=SignInWaysResponse)
async def sign_in_ways(request: Request, person: Person) -> SignInWaysResponse | JSONResponse:
    """For Account's "Masuk & keamanan" card: the person's own email, shown to them only."""
    answer = await web_state(request).ava.call("GET", f"/v1/people/{person.user_id}/account")
    if answer.status_code != OK:
        return forwarded(answer)
    account: AccountResponse = answer.json()
    return SignInWaysResponse(
        email=account["email"],
        has_password=account["has_password"],
        password_min_length=account["password_min_length"],
        has_telegram=account["telegram_user_id"] is not None,
        username=account["username"],
        email_notice_version=account["email_notice_version"],
        can_remove_email=account["has_chat"],
    )
