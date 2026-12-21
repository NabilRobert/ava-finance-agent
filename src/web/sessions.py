"""Who is signed in, and the checks every web route makes (D22).

The session lives in a signed, HTTP-only cookie (Starlette's SessionMiddleware):
Ava's user id, the Telegram id, and a CSRF token. A newcomer who hasn't accepted
the agreement yet (D35) has no user id: the cookie holds their verified Telegram
id and name instead, or, for a newcomer by email (D94), the address their code proved,
and only the agreement's routes and signing out accept it.
A session lasts a week from signing in, however often it's used (D22): Starlette re-signs
the cookie on every answer, so its own max_age counts from the last visit, and a copied
cookie would never end. `signed_in_at` is the moment of signing in, and every check of the
session drops one older than `SESSION_WEEK_SECONDS`. Every call to Ava for a signed-in
person also carries the session (`carry_session`), and Ava refuses one that was signed out
everywhere since (ava/signin/web_sessions.py); the web then clears the cookie (web/app.py).
A change (any method but GET) must send that token back in `X-CSRF-Token`; a page
on another site can send the cookie but can't read the token. Signing in has no
token yet, so it needs `X-Requested-With: ava` instead, which a plain cross-site
form can't send.
"""

import hmac
import secrets
import time
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request

from ava_client.signin import WEB_SESSION
from web.login import TelegramLogin
from web.state import web_state

CSRF_TOKEN_BYTES = 32
SESSION_WEEK_SECONDS = 7 * 24 * 60 * 60  # then sign in with Telegram again (D22)
# A newcomer by email has this long to accept the agreement, then the code is asked again:
# long enough to read it, short enough that a forgotten tab can't open an account later.
SIGNUP_WINDOW_SECONDS = 30 * 60
SIGNUP_EMAIL = "signup_email"  # the session key holding a newcomer's proven address
SIGNUP_LANGUAGE = "signup_language"  # and the language their page was in
AVA_HEADER_VALUE = "ava"


@dataclass(frozen=True)
class SignedIn:
    user_id: str
    telegram_user_id: int | None  # None for an email sign-up that hasn't connected Telegram
    is_admin: bool


def start_session(
    request: Request, user_id: str, telegram_user_id: int | None, signed_in_at: int | None = None
) -> str:
    """A fresh session for this person; returns its CSRF token. `signed_in_at` is now,
    unless Ava gave a later second (a password change's cut-off)."""
    request.session.clear()
    csrf_token = secrets.token_urlsafe(CSRF_TOKEN_BYTES)
    request.session.update(
        user_id=user_id,
        telegram_user_id=telegram_user_id,
        csrf_token=csrf_token,
        signed_in_at=signed_in_at or int(time.time()),
    )
    return csrf_token


def start_newcomer_session(request: Request, login: TelegramLogin) -> str:
    """A session for a verified Telegram login Ava doesn't keep yet (D35); returns its CSRF token.

    Until they accept the agreement, only this cookie, in their own browser, holds
    their Telegram id and name: Ava's database holds nothing of theirs. The name is
    needed to register them when they accept.
    """
    request.session.clear()
    csrf_token = secrets.token_urlsafe(CSRF_TOKEN_BYTES)
    request.session.update(
        telegram_user_id=login.telegram_user_id,
        display_name=login.display_name,
        username=login.username,
        csrf_token=csrf_token,
        signed_in_at=int(time.time()),
    )
    return csrf_token


def start_email_newcomer_session(request: Request, email: str, language: str) -> str:
    """A session for a newcomer by email whose code proved an inbox on no account (D94);
    returns its CSRF token. Like a Telegram newcomer's, the cookie is all there is until they
    accept: Ava keeps nothing of theirs yet."""
    request.session.clear()
    csrf_token = secrets.token_urlsafe(CSRF_TOKEN_BYTES)
    request.session.update(
        {SIGNUP_EMAIL: email, SIGNUP_LANGUAGE: language},
        csrf_token=csrf_token,
        signed_in_at=int(time.time()),
    )
    return csrf_token


def proven_email(request: Request) -> str | None:
    """The address a newcomer by email proved; None for any other session. One older than
    `SIGNUP_WINDOW_SECONDS`, or held while WEB_SIGNUP_ON is off, is cleared and gives None,
    so the page shows sign-in again."""
    email = request.session.get(SIGNUP_EMAIL)
    if not isinstance(email, str):
        return None
    signed_in_at = request.session.get("signed_in_at")
    is_fresh = isinstance(signed_in_at, int) and time.time() - signed_in_at < SIGNUP_WINDOW_SECONDS
    if not (is_fresh and web_state(request).settings.web_signup_on):
        request.session.clear()
        return None
    return email


def drop_expired_session(request: Request) -> None:
    """Clears a session signed in over a week ago, or one from before `signed_in_at` was kept."""
    signed_in_at = request.session.get("signed_in_at")
    is_current = isinstance(signed_in_at, int) and time.time() - signed_in_at < SESSION_WEEK_SECONDS
    if not is_current:
        request.session.clear()


def carry_session(request: Request) -> None:
    """Names this request's session on every call to Ava it makes, so Ava can refuse one
    that was signed out everywhere. A newcomer's session (no user id yet) carries none."""
    user_id = request.session.get("user_id")
    signed_in_at = request.session.get("signed_in_at")
    if isinstance(user_id, str) and isinstance(signed_in_at, int):
        WEB_SESSION.set(f"{user_id} {signed_in_at}")


async def signed_in(request: Request) -> SignedIn:
    """Async on purpose: a plain function would run in a worker thread, and the session it
    sets for Ava's calls (`carry_session`) wouldn't reach the route."""
    drop_expired_session(request)
    carry_session(request)
    user_id = request.session.get("user_id")
    if not isinstance(user_id, str):
        raise HTTPException(status_code=401, detail="sign in first")
    telegram_user_id = telegram_id_of(request)
    admin_id = web_state(request).settings.admin_telegram_id
    is_admin = admin_id is not None and admin_id == telegram_user_id
    return SignedIn(user_id, telegram_user_id, is_admin)


def telegram_id_of(request: Request) -> int | None:
    telegram_user_id = request.session.get("telegram_user_id")
    return telegram_user_id if isinstance(telegram_user_id, int) else None


def _check_csrf(request: Request, csrf_token: str | None) -> None:
    expected = str(request.session.get("csrf_token", ""))
    if not expected or not hmac.compare_digest((csrf_token or "").encode(), expected.encode()):
        raise HTTPException(
            status_code=403, detail="missing or wrong X-CSRF-Token: reload the page"
        )


def checked_change(
    request: Request,
    person: Annotated[SignedIn, Depends(signed_in)],
    csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
) -> SignedIn:
    """A signed-in person's change, with the session's CSRF token."""
    _check_csrf(request, csrf_token)
    return person


async def checked_login(
    request: Request,
    csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
) -> int | None:
    """A change from any signed-in session: a Telegram login Ava doesn't keep yet (D35),
    or a person Ava keeps, Telegram or email (D73).

    Returns the Telegram id, None for an email sign-up without one, or for a newcomer by
    email (D94), whose session holds only the address their code proved. For accepting the
    agreement and signing out, which a newcomer who hasn't accepted must be able to do.
    Async for the same reason as `signed_in`: the session it names for Ava (bug 60, so a
    session signed out everywhere can't accept the agreement) must reach the route.
    """
    drop_expired_session(request)
    carry_session(request)
    telegram_user_id = telegram_id_of(request)
    has_user_id = isinstance(request.session.get("user_id"), str)
    if telegram_user_id is None and not has_user_id and proven_email(request) is None:
        raise HTTPException(status_code=401, detail="sign in first")
    _check_csrf(request, csrf_token)
    return telegram_user_id


def from_ava_page(
    requested_with: Annotated[str | None, Header(alias="X-Requested-With")] = None,
) -> None:
    if requested_with != AVA_HEADER_VALUE:
        raise HTTPException(status_code=403, detail="sign in from Yosan's own page")


def admin_only(person: SignedIn) -> SignedIn:
    if not person.is_admin:
        raise HTTPException(status_code=403, detail="the admin console is for the admin only")
    return person


Person = Annotated[SignedIn, Depends(signed_in)]
Change = Annotated[SignedIn, Depends(checked_change)]
LoginChange = Annotated[int | None, Depends(checked_login)]
