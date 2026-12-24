"""Create an account after Sign in found no account (D107): the server kept what it had
just proven, the inbox (a right code) or the Telegram login (Telegram's signature), in this
browser's session for the sign-up window, so the page needs no second code and no second tap.

POST /api/login/email/sign-up     the kept inbox starts a newcomer by email (D94)
POST /api/login/telegram/sign-up  the kept Telegram login starts a Telegram newcomer (D35)

Each answers 410 once the window has passed or nothing is kept. A kept proof works once per
cookie: a copy of the cookie could replay it, as a copied newcomer cookie can, and Ava's
proof-time check on accepting covers both (bug 85). Sign in's no_account answers themselves
come from routes/email.py and routes/account.py.
"""

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from web.routes.email import CODE_GONE, EMAIL_SIGNIN_ON, GONE, SessionStartedResponse
from web.sessions import (
    from_ava_page,
    start_email_newcomer_session,
    start_newcomer_session,
    take_no_account_email,
    take_no_account_telegram,
)

router = APIRouter()
TELEGRAM_GONE = "that sign-in has expired: sign in again"


@router.post(
    "/api/login/email/sign-up",
    dependencies=[EMAIL_SIGNIN_ON, Depends(from_ava_page)],
    response_model=SessionStartedResponse,
)
async def sign_up_with_proven_email(request: Request) -> SessionStartedResponse | JSONResponse:
    """The inbox's code was spent on Sign in, so the kept address stands in for it."""
    kept = take_no_account_email(request)
    if kept is None:
        return JSONResponse({"detail": CODE_GONE}, status_code=GONE)
    csrf_token = start_email_newcomer_session(request, kept.email, kept.language, kept.proven_at)
    return SessionStartedResponse(status="unregistered", csrf_token=csrf_token)


@router.post(
    "/api/login/telegram/sign-up", dependencies=[Depends(from_ava_page)], response_model=None
)
async def sign_up_with_kept_telegram(request: Request) -> dict[str, str] | JSONResponse:
    """Not behind EMAIL_SIGNIN_ON: Telegram signs in with email off."""
    kept = take_no_account_telegram(request)
    if kept is None:
        return JSONResponse({"detail": TELEGRAM_GONE}, status_code=GONE)
    return {"status": "unregistered", "csrf_token": start_newcomer_session(request, kept)}
