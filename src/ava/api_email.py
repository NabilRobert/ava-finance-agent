"""Email sign-in and sign-up routes (D74). The web back end calls them; people never do.

POST /v1/email-codes                  mail a 6-digit code to an address (any address)
POST /v1/email-codes/redeem           a right code signs in, or opens a new account
POST /v1/password-signin              email and password, when a password is set
POST /v1/people/{user_id}/email       add or change a signed-in person's email, by code
PUT  /v1/people/{user_id}/password    set or change the password; every session ends

Sending a code answers the same for every address, known or not (the never-reveal rule).
A wrong password and an unknown email answer the same 401. Only a person who has just
proved an inbox with its code learns that it is another account's (409).
"""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from ava.agreement import Language
from ava.api_shared import AvaState, state_of
from ava.email_accounts import (
    set_email,
    set_password_hash,
    sign_in_by_email,
    sign_in_by_password,
)
from ava.email_address import checked_email, email_key
from ava.email_codes import (
    EMAIL_CODE_DIGITS,
    EMAIL_CODE_LIFETIME,
    IssuedCode,
    TooManyCodes,
    email_code_key,
    issue_email_code,
    spend_email_code,
    withdraw_email_code,
)
from ava.email_sender import CodeEmail, SendingRefused
from ava.passwords import MAX_PASSWORD_LENGTH, hash_password, is_acceptable
from ava.web_sessions import end_sessions
from ava.web_signin import SignedInPerson, WrongCode

router = APIRouter()
NO_SENDER = (
    "email sign-in isn't set up: the email sender needs its domain (RESEND_API_KEY and "
    "AVA_EMAIL_FROM), so sign in with Telegram for now"
)
SENDING_PAUSED = "Yosan can't send codes right now: try again later, or sign in with Telegram"
NOT_AN_EMAIL = "that isn't an email address: check it and try again"
CODE_GONE = "that code is used or expired: ask for a new one"
WRONG_CODE = "that code is wrong: check the latest email from Yosan"
# Also the answer after 5 wrong tries, which pause the password (bug 63), hence the way on.
WRONG_PASSWORD = "wrong email or password: after a few tries, sign in with an email code"  # noqa: S105
TAKEN = "that email is already another Yosan account's: sign in with it instead"
TOO_SHORT = "a password needs at least 10 characters"
NO_EMAIL = "add an email before setting a password"
MAX_EMAIL_TYPED = 320  # longer than any real address; checked_email does the real check


class CodeRequest(BaseModel):
    email: str = Field(max_length=MAX_EMAIL_TYPED)
    language: Language = "id"


class CodeAnswer(BaseModel):
    email: str = Field(max_length=MAX_EMAIL_TYPED)
    code: str = Field(pattern=rf"^[0-9]{{{EMAIL_CODE_DIGITS}}}$")
    language: Language = "id"


class PasswordSignIn(BaseModel):
    email: str = Field(max_length=MAX_EMAIL_TYPED)
    password: str = Field(max_length=MAX_PASSWORD_LENGTH)


class NewPassword(BaseModel):
    password: str = Field(max_length=MAX_PASSWORD_LENGTH)


def _address(typed: str) -> str:
    address = checked_email(typed)
    if address is None:
        raise HTTPException(status_code=422, detail=NOT_AN_EMAIL)
    return address


def _person_body(person: SignedInPerson) -> dict[str, Any]:
    return {
        "user_id": str(person.user_id),
        "telegram_user_id": person.telegram_user_id,
        "status": person.status,
        "session_from": person.session_from,
    }


def _refused_code(spent: bool | WrongCode) -> JSONResponse | None:
    if isinstance(spent, WrongCode):
        return JSONResponse({"detail": WRONG_CODE, "tries_left": spent.tries_left}, 401)
    return None if spent else JSONResponse({"detail": CODE_GONE}, 410)


async def _spend(state: AvaState, connection: Any, body: CodeAnswer) -> bool | WrongCode:
    key = email_code_key(state.keys.master_key)
    inbox = email_key(_address(body.email))
    return await spend_email_code(connection, key, inbox, body.code, datetime.now(UTC))


async def _issue(state: AvaState, inbox: str) -> IssuedCode | TooManyCodes:
    """A new code, committed before it is sent: the send then holds no row lock, and an
    email that arrives after a timeout carries a code that works (D86)."""
    key = email_code_key(state.keys.master_key)
    async with state.engine.begin() as connection:
        return await issue_email_code(connection, key, inbox, datetime.now(UTC))


async def _take_back(state: AvaState, inbox: str, issued: IssuedCode) -> None:
    """A refused send's code stops working, the one it replaced works again, and the inbox
    gets its code back."""
    key = email_code_key(state.keys.master_key)
    async with state.engine.begin() as connection:
        await withdraw_email_code(connection, key, inbox, issued)


@router.post("/v1/email-codes", status_code=202)
async def send_email_code(request: Request, body: CodeRequest) -> Any:
    state = state_of(request)
    if state.email_sender is None:
        raise HTTPException(status_code=503, detail=NO_SENDER)
    address = _address(body.email)
    issued = await _issue(state, email_key(address))
    if isinstance(issued, TooManyCodes):
        detail = {"detail": "too many codes", "minutes_left": issued.minutes_left}
        return JSONResponse(detail, status_code=429)
    minutes = EMAIL_CODE_LIFETIME // timedelta(minutes=1)
    try:
        # No transaction is open here. An unsure send returns like a sent one (resend_sender.py).
        await state.email_sender.send_code(CodeEmail(address, issued.code, minutes, body.language))
    except SendingRefused:
        await _take_back(state, email_key(address), issued)
        paused = {"detail": SENDING_PAUSED, "reason": "sending_paused"}
        return JSONResponse(paused, status_code=503)
    return {"status": "sent", "minutes": minutes, "code_digits": EMAIL_CODE_DIGITS}


@router.post("/v1/email-codes/redeem")
async def redeem_email_code(request: Request, body: CodeAnswer) -> Any:
    state = state_of(request)
    async with state.engine.begin() as connection:
        refused = _refused_code(await _spend(state, connection, body))
        if refused is not None:
            return refused
        signed_in = await sign_in_by_email(
            connection, _address(body.email), body.language, datetime.now(UTC)
        )
    return {**_person_body(signed_in.person), "is_new": signed_in.is_new}


@router.post("/v1/password-signin")
async def password_signin(request: Request, body: PasswordSignIn) -> Any:
    state = state_of(request)
    async with state.engine.begin() as connection:
        person = await sign_in_by_password(
            connection, _address(body.email), body.password, datetime.now(UTC)
        )
    if person is None:
        raise HTTPException(status_code=401, detail=WRONG_PASSWORD)
    return _person_body(person)


@router.post("/v1/people/{user_id}/email")
async def add_email(request: Request, user_id: uuid.UUID, body: CodeAnswer) -> Any:
    state = state_of(request)
    async with state.engine.begin() as connection:
        refused = _refused_code(await _spend(state, connection, body))
        if refused is not None:
            return refused
        if not await set_email(connection, user_id, _address(body.email), datetime.now(UTC)):
            raise HTTPException(status_code=409, detail=TAKEN)
    return {"status": "verified"}


@router.put("/v1/people/{user_id}/password")
async def change_password(request: Request, user_id: uuid.UUID, body: NewPassword) -> Any:
    """Every web session ends. Sessions are stamped to the second, so the cut-off is the
    next whole second: every session so far is before it, and `session_from` (that second)
    lets the web start this browser's fresh session on the right side of it."""
    if not is_acceptable(body.password):
        raise HTTPException(status_code=422, detail=TOO_SHORT)
    password_hash = await hash_password(body.password)  # before the transaction: it's slow
    state = state_of(request)
    now = datetime.now(UTC)
    cut_off = (now + timedelta(seconds=1)).replace(microsecond=0)
    async with state.engine.begin() as connection:
        if not await set_password_hash(connection, user_id, password_hash, now):
            raise HTTPException(status_code=409, detail=NO_EMAIL)
        await end_sessions(connection, user_id, cut_off)
    return {"ended_at": cut_off.isoformat(), "session_from": int(cut_off.timestamp())}
