"""An existing account's email and password (D74, D92). The web back end calls these for the
signed-in person; people never call them.

POST   /v1/people/{user_id}/email-code   mail a code to the new address, once the email
                                          clause is accepted
POST   /v1/people/{user_id}/email        the code saves the address and records the clause
DELETE /v1/people/{user_id}/email        remove the address and the password
PUT    /v1/people/{user_id}/password     set or change the password; every session ends
POST   /v1/people/{user_id}/password/not-me   "Not me" on a password notice: every session
                                              ends and the password is removed

The email clause (src/ava/signin/email_terms.py) is shown before the code is sent, and both
requests carry the version shown: an older one is refused (409) so the page shows the new
text. Its acceptance is recorded with the verified address, in one transaction. Removing
ends every web session, as a password change does, since an email sign-in may be why it
goes; it is refused while the email is the account's only way in.

An address on a web sign-up that never connected a chat (bug 112) is handed over: the right
code proves the inbox, whose holder could sign into that sign-up anyway, so it is cancelled
(`signin/signup_cancel.py`) and the address added here, in one transaction. An approved,
declined or connected account's address answers 409 as before.

An email on the blocked list (a blocked person the purge deleted, bug 86) can't be added
back by a new account: the right code then answers 410 like a used one, and the code is
spent. Sending the code is unchanged, so nothing shows that someone was blocked.

An inbox whose owner reported a code (D97) is paused for a day: asking answers as sent and
nothing goes, so a signed-in stranger can't keep mailing someone else's inbox.
"""

import uuid
from datetime import UTC, datetime
from typing import Final, Literal

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.api.code_emails import CodeToSend, code_email
from ava.api.email import (
    CODE_GONE,
    MAX_EMAIL_TYPED,
    TOO_SHORT,
    CodeAnswerBody,
    CodeSentResponse,
    code_sent,
    issue_code,
    refused_code,
    sender_of,
    spend_code,
    take_back_code,
    too_many,
    typed_address,
)
from ava.api.shared import state_of
from ava.deletion.blocked_list import is_blocked_email
from ava.deletion.owners import owner_exists
from ava.metadata.records import Owner
from ava.metadata.vocabulary import OwnerKind
from ava.offered_languages import OfferedOrFallback
from ava.plans.free_month_list import note_if_free_month_used
from ava.signin.email_accounts import (
    account_of,
    has_chat,
    remove_email,
    set_email,
    set_password_hash,
)
from ava.signin.email_address import email_key
from ava.signin.email_codes import TooManyCodes
from ava.signin.email_notices import queue_email_notice, remove_email_after_not_me
from ava.signin.email_sender import SendingRefused
from ava.signin.email_terms import NOTICE_VERSION, accept_email_terms
from ava.signin.email_themes import MAX_THEME_TYPED, theme_named
from ava.signin.password_notices import queue_password_notice, remove_password_after_not_me
from ava.signin.passwords import MAX_PASSWORD_LENGTH, hash_password, is_acceptable
from ava.signin.signup_cancel import cancel_signup
from ava.signin.web_sessions import end_sessions, session_cut_off

router = APIRouter()
SENDING_PAUSED = "Yosan can't send codes right now: try again later"
# The 503's machine-readable reason, which the page reads to say "try later".
PAUSED_REASON: Final[Literal["sending_paused"]] = "sending_paused"
TAKEN = "that email is already another Yosan account's: sign in with it instead"
NO_EMAIL = "add an email before setting a password"
NOT_ADDED = "this account has no email to remove"
ONLY_WAY_IN = "the email is this account's only way in: connect Telegram before removing it"
OLD_TERMS = "the email clause changed: read the new one and accept it again"
NO_PERSON = "no Yosan account with that id"


class AddEmailCodeBody(BaseModel):
    """An address a signed-in person adds, with the email clause's version they were shown."""

    email: str = Field(max_length=MAX_EMAIL_TYPED)
    language: OfferedOrFallback = "id"
    style: str = Field(default="", max_length=MAX_THEME_TYPED)  # the email's look (D96)
    accepted_notice_version: int  # the email clause's version the page showed


class AddEmailBody(CodeAnswerBody):
    """The code that came to the added address, with the clause's version shown."""

    accepted_notice_version: int


class NewPasswordBody(BaseModel):
    """The password a signed-in person sets or changes."""

    password: str = Field(max_length=MAX_PASSWORD_LENGTH)


class EmailVerifiedResponse(BaseModel):
    """The code was right: the address is saved and the email clause recorded."""

    status: Literal["verified"] = "verified"


class SessionsEndedResponse(BaseModel):
    """Every web session ended at `ended_at`; this browser's new one starts at `session_from`."""

    ended_at: datetime
    session_from: int


def _refuse_old_terms(accepted: int) -> None:
    if accepted != NOTICE_VERSION:
        raise HTTPException(status_code=409, detail=OLD_TERMS)


def _sessions_ended(cut_off: datetime) -> SessionsEndedResponse:
    return SessionsEndedResponse(ended_at=cut_off, session_from=int(cut_off.timestamp()))


@router.post("/v1/people/{user_id}/email-code", status_code=202, response_model=CodeSentResponse)
async def send_add_email_code(
    request: Request, user_id: uuid.UUID, body: AddEmailCodeBody
) -> CodeSentResponse | JSONResponse:
    """Any address may get this code: the person is signed in, and only the code typed back
    says whether the inbox is another account's (409 then)."""
    _refuse_old_terms(body.accepted_notice_version)
    state = state_of(request)
    sender = sender_of(state)
    address = typed_address(body.email)
    async with state.engine.connect() as connection:
        if not await owner_exists(connection, Owner(kind=OwnerKind.USER, owner_id=user_id)):
            raise HTTPException(status_code=404, detail=NO_PERSON)
        # A report from this email tells the inbox's own account, never the asker (D97).
        inbox_owner = await account_of(connection, address)
    issued = await issue_code(state, email_key(address))
    if isinstance(issued, TooManyCodes):
        return too_many(issued)
    sent = code_sent()
    if issued.is_paused:
        return sent
    theme = theme_named(body.style)
    sending = CodeToSend(address, inbox_owner, issued.code, body.language, theme)
    email = await code_email(state, sending, sent.minutes)
    try:
        await sender.send_code(email)
    except SendingRefused:
        await take_back_code(state, email_key(address), issued)
        return JSONResponse({"detail": SENDING_PAUSED, "reason": PAUSED_REASON}, 503)
    return sent


@router.post("/v1/people/{user_id}/email", response_model=EmailVerifiedResponse)
async def add_email(
    request: Request, user_id: uuid.UUID, body: AddEmailBody
) -> EmailVerifiedResponse | JSONResponse:
    _refuse_old_terms(body.accepted_notice_version)
    state = state_of(request)
    now = datetime.now(UTC)
    async with state.engine.begin() as connection:
        refused = refused_code(await spend_code(state, connection, body))
        if refused is not None:
            return refused
        address = typed_address(body.email)
        if await is_blocked_email(connection, state.keys.master_key, address):
            return JSONResponse({"detail": CODE_GONE}, 410)
        if not await _take_address(connection, user_id, address, now):
            raise HTTPException(status_code=409, detail=TAKEN)
        await queue_email_notice(connection, user_id, now)  # for a WhatsApp-only person
        await note_if_free_month_used(connection, state.keys.master_key, user_id, now)  # D160
        await accept_email_terms(connection, user_id, body.accepted_notice_version, now)
    return EmailVerifiedResponse()


async def _take_address(
    connection: AsyncConnection, user_id: uuid.UUID, address: str, now: datetime
) -> bool:
    """Saves the proven address on this account, first cancelling the unconnected web
    sign-up holding it, if one does; False when another kind of account has it."""
    holder = await account_of(connection, address)
    if holder is not None and holder != user_id:
        await cancel_signup(connection, holder, now)  # False for any other account: kept
    return await set_email(connection, user_id, address, now)


@router.delete("/v1/people/{user_id}/email", response_model=SessionsEndedResponse)
async def delete_email(request: Request, user_id: uuid.UUID) -> SessionsEndedResponse:
    cut_off = session_cut_off(datetime.now(UTC))
    async with state_of(request).engine.begin() as connection:
        # The email's row, then the person's, as password_notices.py locks them. The chat is
        # looked for after both, so disconnecting it at the same time can't take both ways in
        # (whatsapp/confirm.py: disconnect); a refusal puts the email back.
        is_removed = await remove_email(connection, user_id)
        await end_sessions(connection, user_id, cut_off)
        if not await has_chat(connection, user_id):
            raise HTTPException(status_code=409, detail=ONLY_WAY_IN)
        if not is_removed:
            raise HTTPException(status_code=404, detail=NOT_ADDED)
    return _sessions_ended(cut_off)


@router.put("/v1/people/{user_id}/password", response_model=SessionsEndedResponse)
async def change_password(
    request: Request, user_id: uuid.UUID, body: NewPasswordBody
) -> SessionsEndedResponse:
    if not is_acceptable(body.password):
        raise HTTPException(status_code=422, detail=TOO_SHORT)
    password_hash = await hash_password(body.password)  # before the transaction: it's slow
    now = datetime.now(UTC)
    cut_off = session_cut_off(now)
    async with state_of(request).engine.begin() as connection:
        if not await set_password_hash(connection, user_id, password_hash, now):
            raise HTTPException(status_code=409, detail=NO_EMAIL)
        await end_sessions(connection, user_id, cut_off)
        await queue_password_notice(connection, user_id, now)  # for a WhatsApp-only person
    return _sessions_ended(cut_off)


@router.post("/v1/people/{user_id}/password/not-me", response_model=SessionsEndedResponse)
async def password_not_me(request: Request, user_id: uuid.UUID) -> SessionsEndedResponse:
    """From the bot's button or WhatsApp's typed answer: the person in that chat is the
    account's own, so the answer needs no proof beyond being theirs."""
    async with state_of(request).engine.begin() as connection:
        cut_off = await remove_password_after_not_me(connection, user_id, datetime.now(UTC))
    if cut_off is None:
        raise HTTPException(status_code=404, detail=NO_PERSON)
    return _sessions_ended(cut_off)


@router.post("/v1/people/{user_id}/email/not-me", response_model=SessionsEndedResponse)
async def email_not_me(request: Request, user_id: uuid.UUID) -> SessionsEndedResponse:
    """From the bot's button or WhatsApp's typed answer to an email notice (bug 138b): as
    password_not_me, the chat's own person needs no proof beyond being theirs."""
    async with state_of(request).engine.begin() as connection:
        cut_off = await remove_email_after_not_me(connection, user_id, datetime.now(UTC))
    if cut_off is None:
        raise HTTPException(status_code=404, detail=NO_PERSON)
    return _sessions_ended(cut_off)
