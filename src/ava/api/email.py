"""Email sign-in routes (D74, D92, D94). The web back end calls them; people never do. The
account's own email and password routes are in `api/account_email.py`, and opening an
account by email in `api/email_signup.py`.

POST /v1/email-codes          mail a sign-in code: to an inbox on an account, or to any
                              inbox while web sign-up is on (D94)
POST /v1/email-codes/redeem   a right code signs into the account its inbox is on; with
                              web sign-up on, an inbox on none answers "unregistered"
POST /v1/password-signin      email and password, when a password is set
POST /v1/password-resets      forgot password: the inbox's code sets a new one and signs in

Email opens no account while WEB_SIGNUP_ON is off (D92). Asking for a code answers the
same for every address, known or not, in the same time (the never-reveal rule): each gets
a code row, so the 3-in-15-minutes limit reads the same, but only an inbox on an account
is sent one, after the answer has gone, and an unknown inbox costs no email and none of
the sender's quota. With web sign-up on, every inbox is sent one, so the answers stay
alike, and a right code for an inbox on no account answers "unregistered": only someone
holding that inbox's code learns it has no account, and nothing is kept until they accept
the agreement (D94). A wrong password and an unknown email answer the same 401. Forgot
password uses the same code, asked for the same way, so it has the same limits and the
same answer for everyone. An inbox whose owner reported a code (D97) is paused for a day:
it answers and counts like any other, and nothing is sent.
"""

import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.api.code_emails import CodeToSend, code_email
from ava.api.shared import AvaState, state_of
from ava.metadata.vocabulary import ApprovalStatus
from ava.offered_languages import OfferedOrFallback
from ava.signin.email_accounts import (
    account_of,
    reset_password_by_email,
    sign_in_by_email,
    sign_in_by_password,
)
from ava.signin.email_address import checked_email, email_key
from ava.signin.email_codes import (
    EMAIL_CODE_DIGITS,
    EMAIL_CODE_LIFETIME,
    IssuedCode,
    TooManyCodes,
    email_code_key,
    issue_email_code,
    spend_email_code,
    withdraw_email_code,
)
from ava.signin.email_sender import EmailSender, SendingRefused
from ava.signin.email_themes import MAX_THEME_TYPED, theme_named
from ava.signin.passwords import (
    MAX_PASSWORD_LENGTH,
    MIN_PASSWORD_LENGTH,
    hash_password,
    is_acceptable,
)
from ava.signin.web_signin import SignedInPerson, WrongCode

router = APIRouter()
log = logging.getLogger(__name__)
NO_SENDER = (
    "email sign-in isn't set up: the email sender needs its domain (RESEND_API_KEY and "
    "AVA_EMAIL_FROM), so sign in with Telegram for now"
)
NOT_AN_EMAIL = "that isn't an email address: check it and try again"
CODE_GONE = "that code is used or expired: ask for a new one"
WRONG_CODE = "that code is wrong: check the latest email from Yosan"
# Also the answer after 5 wrong tries, which pause the password (bug 63), hence the way on.
WRONG_PASSWORD = "wrong email or password: after a few tries, sign in with an email code"  # noqa: S105
TOO_SHORT = f"a password needs at least {MIN_PASSWORD_LENGTH} characters"
MAX_EMAIL_TYPED = 320  # longer than any real address; checked_email does the real check


class CodeRequestBody(BaseModel):
    """An address asking for a sign-in code."""

    email: str = Field(max_length=MAX_EMAIL_TYPED)
    language: OfferedOrFallback = "id"
    # The web theme the page shows, for the email's look (D96); one Ava doesn't know gets
    # the default theme, so a newer page never stops a code.
    style: str = Field(default="", max_length=MAX_THEME_TYPED)


class CodeAnswerBody(BaseModel):
    """An address and the code that came to it."""

    email: str = Field(max_length=MAX_EMAIL_TYPED)
    code: str = Field(pattern=rf"^[0-9]{{{EMAIL_CODE_DIGITS}}}$")
    language: OfferedOrFallback = "id"


class PasswordResetBody(CodeAnswerBody):
    """Forgot password: the inbox's code and the new password."""

    password: str = Field(max_length=MAX_PASSWORD_LENGTH)


class PasswordSignIn(BaseModel):
    email: str = Field(max_length=MAX_EMAIL_TYPED)
    password: str = Field(max_length=MAX_PASSWORD_LENGTH)


class CodeSentResponse(BaseModel):
    """A code was issued; a sign-in code is sent only if the inbox is on an account."""

    status: Literal["sent"] = "sent"
    minutes: int  # how long the code works
    code_digits: int


class NewcomerByEmailResponse(BaseModel):
    """A right code for an inbox on no account, while web sign-up is on (D94): nobody is
    signed in or created; the web keeps the proven address until they accept."""

    status: Literal["unregistered"] = "unregistered"
    email: str  # the address as checked, trimmed and with its domain lower-cased


class SignedInResponse(BaseModel):
    """The person a code or a password signed in, for the web to start their session."""

    user_id: uuid.UUID
    telegram_user_id: int | None  # None while no Telegram is connected (WhatsApp only)
    status: ApprovalStatus
    session_from: int  # the second the new session is stamped with, after any cut-off


def typed_address(typed: str) -> str:
    address = checked_email(typed)
    if address is None:
        raise HTTPException(status_code=422, detail=NOT_AN_EMAIL)
    return address


def sender_of(state: AvaState) -> EmailSender:
    if state.email_sender is None:
        raise HTTPException(status_code=503, detail=NO_SENDER)
    return state.email_sender


def code_minutes() -> int:
    return EMAIL_CODE_LIFETIME // timedelta(minutes=1)


def code_sent() -> CodeSentResponse:
    return CodeSentResponse(minutes=code_minutes(), code_digits=EMAIL_CODE_DIGITS)


def too_many(refused: TooManyCodes) -> JSONResponse:
    refusal = {"detail": "too many codes", "minutes_left": refused.minutes_left}
    return JSONResponse(refusal, status_code=429)


def refused_code(spent: bool | WrongCode) -> JSONResponse | None:
    """The answer for a code that didn't work (401 wrong, 410 used or expired); None when it
    worked and the route goes on."""
    if isinstance(spent, WrongCode):
        return JSONResponse({"detail": WRONG_CODE, "tries_left": spent.tries_left}, 401)
    return None if spent else JSONResponse({"detail": CODE_GONE}, 410)


async def spend_code(
    state: AvaState, connection: AsyncConnection, body: CodeAnswerBody
) -> bool | WrongCode:
    key = email_code_key(state.keys.master_key)
    inbox = email_key(typed_address(body.email))
    return await spend_email_code(connection, key, inbox, body.code, datetime.now(UTC))


async def issue_code(state: AvaState, inbox: str) -> IssuedCode | TooManyCodes:
    """A new code, committed before it is sent: the send then holds no row lock, and an
    email that arrives after a timeout carries a code that works (D86)."""
    key = email_code_key(state.keys.master_key)
    async with state.engine.begin() as connection:
        return await issue_email_code(connection, key, inbox, datetime.now(UTC))


async def take_back_code(state: AvaState, inbox: str, issued: IssuedCode) -> None:
    """A refused send's code stops working, the one it replaced works again, and the inbox
    gets its code back. Only for Account's add-email, which says so (503); the sign-in path
    keeps the code counted (bug 80)."""
    key = email_code_key(state.keys.master_key)
    async with state.engine.begin() as connection:
        await withdraw_email_code(connection, key, inbox, issued)


def signed_in_response(person: SignedInPerson) -> SignedInResponse:
    return SignedInResponse(
        user_id=person.user_id,
        telegram_user_id=person.telegram_user_id,
        status=ApprovalStatus(person.status),
        session_from=person.session_from,
    )


async def _send_after_answering(state: AvaState, sender: EmailSender, sending: CodeToSend) -> None:
    """A sign-in code's send, after the answer went: a refusal can't change what the asker
    sees, which would tell a known inbox apart. Only the log says so. The code stays
    counted: giving it back, as Account's add-email does, would let a known inbox ask more
    often than an unknown one while the sender refuses, which tells them apart too (bug 80).
    Its report token is saved here too, so the answer never waits on it (D97)."""
    email = await code_email(state, sending, code_minutes())
    try:
        await sender.send_code(email)
    except SendingRefused:
        log.warning("a sign-in code wasn't sent: the email sender refused for now")


@router.post("/v1/email-codes", status_code=202, response_model=CodeSentResponse)
async def send_email_code(
    request: Request, body: CodeRequestBody, background: BackgroundTasks
) -> CodeSentResponse | JSONResponse:
    state = state_of(request)
    sender = sender_of(state)
    address = typed_address(body.email)
    issued = await issue_code(state, email_key(address))
    if isinstance(issued, TooManyCodes):
        return too_many(issued)
    async with state.engine.connect() as connection:
        user_id = await account_of(connection, address)
    is_wanted = user_id is not None or state.is_web_signup_on
    if is_wanted and not issued.is_paused:
        theme = theme_named(body.style)
        sending = CodeToSend(address, user_id, issued.code, body.language, theme)
        background.add_task(_send_after_answering, state, sender, sending)
    return code_sent()


@router.post("/v1/email-codes/redeem", response_model=SignedInResponse | NewcomerByEmailResponse)
async def redeem_email_code(
    request: Request, body: CodeAnswerBody
) -> SignedInResponse | NewcomerByEmailResponse | JSONResponse:
    """While web sign-up is off, an inbox on no account was never sent its code, so a right
    one there is a guess: it reads like a used code, and nobody is signed in or created.
    While it is on, the code was sent, so it proves the inbox of a newcomer (D94)."""
    state = state_of(request)
    async with state.engine.begin() as connection:
        refused = refused_code(await spend_code(state, connection, body))
        if refused is not None:
            return refused
        address = typed_address(body.email)
        person = await sign_in_by_email(connection, address, datetime.now(UTC))
    if person is None and state.is_web_signup_on:
        return NewcomerByEmailResponse(email=address)
    if person is None:
        return JSONResponse({"detail": CODE_GONE}, 410)
    return signed_in_response(person)


@router.post("/v1/password-signin", response_model=SignedInResponse)
async def password_signin(request: Request, body: PasswordSignIn) -> SignedInResponse:
    state = state_of(request)
    async with state.engine.begin() as connection:
        person = await sign_in_by_password(
            connection, typed_address(body.email), body.password, datetime.now(UTC)
        )
    if person is None:
        raise HTTPException(status_code=401, detail=WRONG_PASSWORD)
    return signed_in_response(person)


@router.post("/v1/password-resets", response_model=SignedInResponse)
async def reset_password(
    request: Request, body: PasswordResetBody
) -> SignedInResponse | JSONResponse:
    """Like redeeming a sign-in code, with a new password: an inbox on no account reads like
    a used code, and the password is hashed first for every address, so the time is the
    same too."""
    if not is_acceptable(body.password):
        raise HTTPException(status_code=422, detail=TOO_SHORT)
    password_hash = await hash_password(body.password)  # before the transaction: it's slow
    state = state_of(request)
    async with state.engine.begin() as connection:
        refused = refused_code(await spend_code(state, connection, body))
        if refused is not None:
            return refused
        address = typed_address(body.email)
        person = await reset_password_by_email(
            connection, address, password_hash, datetime.now(UTC)
        )
    if person is None:
        return JSONResponse({"detail": CODE_GONE}, 410)
    return signed_in_response(person)
