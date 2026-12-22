"""Opening an account by email (D94). The web back end calls it; people never do.

POST /v1/email-signups   a newcomer whose code proved their inbox accepts the agreement:
                         a pending account opens, or the inbox's account signs in

It exists only while WEB_SIGNUP_ON is on: off, it answers 404 before anything else, so
email opens no account (D92) even if the web back end were switched on by mistake. The
web sends only an address it saw Ava accept a right code for (`/v1/email-codes/redeem`
answering "unregistered"); Ava trusts the web back end with that, as with Telegram logins.

An email on the blocked list (a blocked person the purge deleted, bug 86) opens nothing and
answers 410 like a used code. Only here: sending and redeeming codes answer as for anyone,
so they still reveal nothing (the never-reveal rule), and only the inbox's holder learns it.
"""

from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from ava.agreement import CURRENT_VERSION, Language
from ava.api.agreement import stale_agreement
from ava.api.email import (
    CODE_GONE,
    MAX_EMAIL_TYPED,
    SignedInResponse,
    signed_in_response,
    typed_address,
)
from ava.api.shared import state_of
from ava.deletion.blocked_list import is_blocked_email
from ava.signin.email_signup import EmailSignUp, sign_up_by_email

router = APIRouter()
NOT_FOUND = 404
GONE = 410


class EmailSignUpBody(BaseModel):
    """A proven inbox and the agreement version its newcomer accepted."""

    email: str = Field(max_length=MAX_EMAIL_TYPED)
    agreement_version: int = Field(gt=0)
    language: Language = "id"
    # When the code proved the inbox (Unix seconds), the web's newcomer session's start:
    # the proof may sign into no account opened before it or signed out everywhere since.
    proven_at: int = Field(gt=0)


@router.post("/v1/email-signups", response_model=SignedInResponse)
async def sign_up(request: Request, body: EmailSignUpBody) -> SignedInResponse | JSONResponse:
    state = state_of(request)
    if not state.is_web_signup_on:
        raise HTTPException(status_code=NOT_FOUND)
    if body.agreement_version != CURRENT_VERSION:
        raise stale_agreement()
    proven_at = datetime.fromtimestamp(body.proven_at, UTC)
    address = typed_address(body.email)
    sign_up_request = EmailSignUp(address, body.agreement_version, body.language, proven_at)
    async with state.engine.begin() as connection:
        if await is_blocked_email(connection, state.keys.master_key, address):
            return JSONResponse({"detail": CODE_GONE}, GONE)
        person = await sign_up_by_email(connection, sign_up_request, datetime.now(UTC))
    if person is None:  # the inbox's account predates the proof, or was signed out since
        return JSONResponse({"detail": CODE_GONE}, GONE)
    return signed_in_response(person)
