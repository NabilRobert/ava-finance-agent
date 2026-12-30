"""Opening an account by email (D94). The web back end calls it; people never do.

POST /v1/email-signups   a newcomer whose code proved their inbox accepts the agreement:
                         a pending account opens, or the inbox's account signs in

It exists only while WEB_SIGNUP_ON is on: off, it answers 404 before anything else, so
email opens no account (D92) even if the web back end were switched on by mistake. The
web sends only an address it saw Ava accept a right code for (`/v1/email-codes/redeem`
answering "unregistered"); Ava trusts the web back end with that, as with Telegram logins.

A request that opens the account sends the one welcome email (D99) after its transaction
commits, in the background: a rolled-back opening sends nothing, and a refused send is only
logged, never undoing the account. An inbox that signs into an account another tab opened
gets none.

An email on the blocked list (a blocked person the purge deleted, bug 86) opens nothing and
answers 410 like a used code. Only here: sending and redeeming codes answer as for anyone,
so they still reveal nothing (the never-reveal rule), and only the inbox's holder learns it.
"""

import logging
from datetime import UTC, datetime

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from ava.agreement import CURRENT_VERSION
from ava.api.agreement import stale_agreement
from ava.api.email import (
    CODE_GONE,
    MAX_EMAIL_TYPED,
    SignedInResponse,
    signed_in_response,
    typed_address,
)
from ava.api.shared import AvaState, state_of
from ava.deletion.blocked_list import is_blocked_email
from ava.offered_languages import OfferedOrFallback
from ava.plans.free_month_list import note_if_free_month_used
from ava.signin.email_sender import SendingRefused, WelcomeEmail
from ava.signin.email_signup import EmailSignUp, sign_up_by_email
from ava.signin.email_themes import MAX_THEME_TYPED, theme_named

router = APIRouter()
log = logging.getLogger(__name__)
NOT_FOUND = 404
GONE = 410


class EmailSignUpBody(BaseModel):
    """A proven inbox and the agreement version its newcomer accepted."""

    email: str = Field(max_length=MAX_EMAIL_TYPED)
    agreement_version: int = Field(gt=0)
    language: OfferedOrFallback = "id"
    # The web theme the page showed when accepting, for the welcome email's look (D99).
    style: str = Field(default="", max_length=MAX_THEME_TYPED)
    # When the code proved the inbox (Unix seconds), the web's newcomer session's start:
    # the proof may sign into no account opened before it or signed out everywhere since.
    proven_at: int = Field(gt=0)


def _welcome_email(state: AvaState, address: str, body: EmailSignUpBody) -> WelcomeEmail:
    """The welcome email for a new account, in the page's language and theme. WhatsApp is
    named while Yosan has a number, as the web shows its WhatsApp row (`api/whatsapp.py`)."""
    is_whatsapp_on = state.whatsapp_number is not None
    return WelcomeEmail(address, body.language, theme_named(body.style), is_whatsapp_on)


async def _send_welcome(state: AvaState, email: WelcomeEmail) -> None:
    """The welcome send, after the answer went and the account is committed: nothing here
    can undo the account, any failure is only logged, and nothing retries (D99). The log
    never names the address."""
    if state.email_sender is None:
        log.warning("no email sender is set up, so no welcome email was sent")
        return
    try:
        await state.email_sender.send_welcome(email)
    except SendingRefused:
        log.warning("a welcome email wasn't sent: the email sender refused for now")
    except Exception as error:  # a sender's bug must never reach the sign-up it follows
        # Only the error's type is logged: its message or traceback could hold the address.
        log.error("a welcome email wasn't sent: the email sender failed (%s)", type(error).__name__)


@router.post("/v1/email-signups", response_model=SignedInResponse)
async def sign_up(
    request: Request, body: EmailSignUpBody, background: BackgroundTasks
) -> SignedInResponse | JSONResponse:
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
        signed_up = await sign_up_by_email(connection, sign_up_request, datetime.now(UTC))
        if signed_up is not None and signed_up.is_new_account:  # D160
            master_key, user_id = state.keys.master_key, signed_up.person.user_id
            await note_if_free_month_used(connection, master_key, user_id, datetime.now(UTC))
    if signed_up is None:  # the inbox's account predates the proof, or was signed out since
        return JSONResponse({"detail": CODE_GONE}, GONE)
    if signed_up.is_new_account:  # committed by now: the transaction above has ended
        background.add_task(_send_welcome, state, _welcome_email(state, address, body))
    return signed_in_response(signed_up.person)
