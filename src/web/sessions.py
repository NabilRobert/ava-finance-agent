"""Who is signed in, and the checks every web route makes (D22).

The session lives in a signed, HTTP-only cookie (Starlette's SessionMiddleware):
Ava's user id, the Telegram id, and a CSRF token. A change (any method but
GET) must send that token back in `X-CSRF-Token`; a page on another site can
send the cookie but can't read the token. Signing in has no token yet, so it
needs `X-Requested-With: ava` instead, which a plain cross-site form can't send.
"""

import hmac
import secrets
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request

from web.state import web_state

CSRF_TOKEN_BYTES = 32
AVA_HEADER_VALUE = "ava"


@dataclass(frozen=True)
class SignedIn:
    user_id: str
    telegram_user_id: int
    is_admin: bool


def start_session(request: Request, user_id: str, telegram_user_id: int) -> str:
    """A fresh session for this person; returns its CSRF token."""
    request.session.clear()
    csrf_token = secrets.token_urlsafe(CSRF_TOKEN_BYTES)
    request.session.update(
        user_id=user_id, telegram_user_id=telegram_user_id, csrf_token=csrf_token
    )
    return csrf_token


def signed_in(request: Request) -> SignedIn:
    user_id = request.session.get("user_id")
    telegram_user_id = request.session.get("telegram_user_id")
    if not isinstance(user_id, str) or not isinstance(telegram_user_id, int):
        raise HTTPException(status_code=401, detail="sign in with Telegram first")
    admin_id = web_state(request).settings.admin_telegram_id
    return SignedIn(
        user_id, telegram_user_id, admin_id is not None and admin_id == telegram_user_id
    )


def checked_change(
    request: Request,
    person: Annotated[SignedIn, Depends(signed_in)],
    csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
) -> SignedIn:
    """A signed-in person's change, with the session's CSRF token."""
    expected = str(request.session.get("csrf_token", ""))
    if not expected or not hmac.compare_digest((csrf_token or "").encode(), expected.encode()):
        raise HTTPException(
            status_code=403, detail="missing or wrong X-CSRF-Token: reload the page"
        )
    return person


def from_ava_page(
    requested_with: Annotated[str | None, Header(alias="X-Requested-With")] = None,
) -> None:
    if requested_with != AVA_HEADER_VALUE:
        raise HTTPException(status_code=403, detail="sign in from Ava's own page")


def admin_only(person: SignedIn) -> SignedIn:
    if not person.is_admin:
        raise HTTPException(status_code=403, detail="the admin console is for the admin only")
    return person


Person = Annotated[SignedIn, Depends(signed_in)]
Change = Annotated[SignedIn, Depends(checked_change)]
