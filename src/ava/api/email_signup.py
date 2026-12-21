"""Opening an account by email (D94). The web back end calls it; people never do.

POST /v1/email-signups   a newcomer whose code proved their inbox accepts the agreement:
                         a pending account opens, or the inbox's account signs in

It exists only while WEB_SIGNUP_ON is on: off, it answers 404 before anything else, so
email opens no account (D92) even if the web back end were switched on by mistake. The
web sends only an address it saw Ava accept a right code for (`/v1/email-codes/redeem`
answering "unregistered"); Ava trusts the web back end with that, as with Telegram logins.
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
from ava.signin.email_signup import EmailSignUp, sign_up_by_email

router = APIRouter()
NOT_FOUND = 404
GONE = 410


class EmailSignUpBody(BaseModel):
    """A proven inbox and the agreement version its newcomer accepted."""

    email: str = Field(max_length=MAX_EMAIL_TYPED)
    agreement_version: int = Field(gt=0)
    language: Language = "id"


@router.post("/v1/email-signups", response_model=SignedInResponse)
async def sign_up(request: Request, body: EmailSignUpBody) -> SignedInResponse | JSONResponse:
    state = state_of(request)
    if not state.is_web_signup_on:
        raise HTTPException(status_code=NOT_FOUND)
    if body.agreement_version != CURRENT_VERSION:
        raise stale_agreement()
    sign_up_request = EmailSignUp(typed_address(body.email), body.agreement_version, body.language)
    async with state.engine.begin() as connection:
        person = await sign_up_by_email(connection, sign_up_request, datetime.now(UTC))
    if person is None:  # the inbox's account was deleted in the same moment
        return JSONResponse({"detail": CODE_GONE}, GONE)
    return signed_in_response(person)
