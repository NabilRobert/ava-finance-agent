"""Ava's WhatsApp routes (D69-D71), behind the caller key like every route.

For the web and the bot, about a signed-in person:
POST   /v1/people/{user_id}/whatsapp/codes   a connect code, Yosan's number and a wa.me link
GET    /v1/people/{user_id}/whatsapp         whether WhatsApp is on, its chat link, and when
                                             this person connected
GET    /v1/whatsapp/chat                     whether WhatsApp is on and its chat link, about
                                             no one: the web's public "Chat on WhatsApp"
DELETE /v1/people/{user_id}/whatsapp         disconnect it, unless it's their only way in

For the WhatsApp service, about a chat:
POST   /v1/whatsapp/claims                   "HUBUNGKAN <code>": whose account, masked
POST   /v1/whatsapp/confirmations            "YA": connect the chat that claimed a code
POST   /v1/whatsapp/people                   the person behind a chat, by its own id
POST   /v1/whatsapp/sign-ups                 "setuju": a stranger's account opens, or a
                                             connected person's newer agreement is accepted (D89)
GET    /v1/people/{user_id}/whatsapp/summary yesterday's summary for a WhatsApp-only person (W6)
POST   /v1/people/{user_id}/whatsapp/notices the admin's fixes, report replies, a
                                          password change and the changed-terms notice
                                          owed to them, now told (D89, D98, D92, D106)

No route here returns a person's phone number: the admin never sees it, and the person
needn't. The service's startup clean-up (whatsapp_rekey.py) is the one exception.
"""

import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.agreement import Language
from ava.agreement.chat_notice import take_whatsapp_notice
from ava.agreement.registration import StaleAgreementError
from ava.api.agreement import stale_agreement
from ava.api.shared import AvaState, CallerKey, refusal_of, state_of
from ava.api.whatsapp_models import (
    BlockedChatResponse,
    ChatPersonResponse,
    ClaimResponse,
    ConfirmationResponse,
    ConnectCodeResponse,
    DisconnectedResponse,
    DueFixResponse,
    DueReplyResponse,
    SignUpResponse,
    UnconnectedChatResponse,
    WhatsAppChatResponse,
    WhatsAppConnectionResponse,
    WhatsAppNoticesResponse,
    WhatsAppPersonResponse,
    WhatsAppSummaryResponse,
)
from ava.deletion.blocked_list import is_blocked_whatsapp
from ava.metadata.vocabulary import ApprovalStatus
from ava.people.freeze_notices import take_freeze_notice
from ava.reports.notices import take_due_replies
from ava.request.gates import Admission
from ava.signin.password_notices import take_password_notice
from ava.signin.signin_notices import take_signin_notice
from ava.whatsapp.confirm import Disconnected, confirm_connect, connection_of, disconnect
from ava.whatsapp.connect import (
    CODE_DIGITS,
    CONNECT_CODE_LIFETIME,
    ClaimStatus,
    WhatsAppChat,
    chat_link,
    claim_connect_code,
    create_connect_code,
    find_chat_owner,
)
from ava.whatsapp.first_chat import is_waiting_for_first_chat
from ava.whatsapp.notices import take_due_fixes
from ava.whatsapp.people import first_message_summary, whatsapp_person
from ava.whatsapp.signup import Signing, SignUpStatus, sign_up_chat

router = APIRouter()
NOT_FOUND = 404
ONLY_WAY_IN = "WhatsApp is this account's only way in: add an email before disconnecting it"
GONE = 410
SECONDS_PER_MINUTE = 60

# What WAHA calls a chat: a LID or `<digits>@c.us`. Anything else isn't a WhatsApp person.
WhatsAppId = Annotated[str, Field(pattern=r"^[0-9A-Za-z._:-]{1,50}@(lid|c\.us)$")]
Phone = Annotated[str, Field(pattern=r"^\d{6,15}$")]
Code = Annotated[str, Field(pattern=rf"^\d{{{CODE_DIGITS}}}$")]


class ChatBody(BaseModel):
    whatsapp_id: WhatsAppId
    phone: Phone | None = None

    def chat(self) -> WhatsAppChat:
        return WhatsAppChat(self.whatsapp_id, self.phone)


class ClaimBody(ChatBody):
    code: Code


class SignUpBody(ChatBody):
    accepted_version: int = Field(ge=1)
    terms_version: int = Field(ge=1)  # WhatsApp's clauses, shown in the same summary (D90)
    language: Language  # the summary's language, which becomes the person's
    is_terms_only: bool = False  # only WhatsApp's clauses were shown (bug 126)


def _whatsapp_off() -> HTTPException:
    return HTTPException(
        status_code=NOT_FOUND, detail="WhatsApp is off: AVA_WHATSAPP_NUMBER is unset"
    )


@router.post("/v1/people/{user_id}/whatsapp/codes", response_model=ConnectCodeResponse)
async def new_code(
    request: Request, user_id: uuid.UUID, caller_key: CallerKey = None
) -> ConnectCodeResponse | JSONResponse:
    """For someone let in (approved, the agreement accepted, no deletion waiting), and, with
    WEB_SIGNUP_ON, a web sign-up waiting for its first chat (D87)."""
    state = state_of(request)
    if state.whatsapp_number is None:
        raise _whatsapp_off()
    async with state.engine.begin() as connection:
        refusal = await refusal_of(
            connection, Admission(caller_key, None, user_id, None), "correct"
        )
        if refusal is not None and not await _is_first_chat(state, connection, user_id):
            return refusal
        code = await create_connect_code(
            connection, state.keys.master_key, user_id, datetime.now(UTC)
        )
    return ConnectCodeResponse(
        code=code.code,
        message=code.message,
        expires_at=code.expires_at.isoformat(),
        minutes=int(CONNECT_CODE_LIFETIME.total_seconds() // SECONDS_PER_MINUTE),
        number=state.whatsapp_number,
        link=code.chat_link(state.whatsapp_number),
    )


async def _is_first_chat(state: AvaState, connection: AsyncConnection, user_id: uuid.UUID) -> bool:
    """A refused person who may still have a code: a waiting web sign-up, switch on (D87)."""
    return state.is_web_signup_on and await is_waiting_for_first_chat(connection, user_id)


def _chat(state: AvaState) -> WhatsAppChatResponse:
    number = state.whatsapp_number
    return WhatsAppChatResponse(
        is_on=number is not None, chat_link=chat_link(number) if number else None
    )


@router.get("/v1/whatsapp/chat", response_model=WhatsAppChatResponse)
async def read_chat(request: Request) -> WhatsAppChatResponse:
    """Settings only, no database: the web passes it to signed-out pages."""
    return _chat(state_of(request))


@router.get("/v1/people/{user_id}/whatsapp", response_model=WhatsAppConnectionResponse)
async def read_connection(request: Request, user_id: uuid.UUID) -> WhatsAppConnectionResponse:
    async with state_of(request).engine.connect() as connection:
        found = await connection_of(connection, user_id)
    chat = _chat(state_of(request))
    return WhatsAppConnectionResponse(
        is_on=chat.is_on,
        chat_link=chat.chat_link,
        connected_at=found.connected_at.isoformat() if found else None,
        is_only_way_in=found is not None and found.is_only_way_in,
    )


@router.delete("/v1/people/{user_id}/whatsapp", response_model=DisconnectedResponse)
async def remove_connection(request: Request, user_id: uuid.UUID) -> DisconnectedResponse:
    async with state_of(request).engine.begin() as connection:
        outcome = await disconnect(connection, user_id)
    if outcome is Disconnected.NOT_CONNECTED:
        raise HTTPException(status_code=NOT_FOUND, detail="no WhatsApp is connected")
    if outcome is Disconnected.ONLY_WAY_IN:
        raise HTTPException(status_code=409, detail=ONLY_WAY_IN)
    return DisconnectedResponse()


async def _is_blocked_chat(request: Request, connection: AsyncConnection, body: ChatBody) -> bool:
    """Whether this chat's WhatsApp id or phone belonged to a blocked person the purge
    deleted (D91): they hear nothing, and can neither sign up nor connect again."""
    master_key = state_of(request).keys.master_key
    return await is_blocked_whatsapp(connection, master_key, body.whatsapp_id, body.phone)


@router.post("/v1/whatsapp/claims", response_model=ClaimResponse)
async def claim(request: Request, body: ClaimBody) -> ClaimResponse:
    """`status` ask, unknown, taken, no_lid (WAHA knows no LID for the chat yet: nothing is
    kept, send again later) or blocked (the service stays silent)."""
    state = state_of(request)
    async with state.engine.begin() as connection:
        if await _is_blocked_chat(request, connection, body):
            return ClaimResponse(status=ClaimStatus.BLOCKED, account=None)
        claimed = await claim_connect_code(
            connection, state.keys.master_key, body.code, body.chat(), datetime.now(UTC)
        )
    return ClaimResponse(status=claimed.status, account=claimed.account)


@router.post("/v1/whatsapp/confirmations", response_model=ConfirmationResponse)
async def confirm(request: Request, body: ChatBody) -> ConfirmationResponse:
    state = state_of(request)
    async with state.engine.begin() as connection:
        is_blocked = await _is_blocked_chat(request, connection, body)
        now = datetime.now(UTC)
        connected = (
            None
            if is_blocked
            else await confirm_connect(connection, body.chat(), now, state.is_web_signup_on)
        )
    if connected is None:
        raise HTTPException(status_code=GONE, detail="no code waits for this chat's YA")
    return ConfirmationResponse(user_id=connected.user_id, is_newcomer=connected.is_newcomer)


@router.post("/v1/whatsapp/people", response_model=ChatPersonResponse)
async def person(request: Request, body: ChatBody) -> ChatPersonResponse:
    """`user_id` null for a chat no account has connected; `status` declined with it when the
    chat belonged to a blocked person (D91), so the service says nothing, as to anyone
    blocked."""
    async with state_of(request).engine.begin() as connection:
        user_id = await find_chat_owner(connection, body.chat())
        if user_id is None:
            if await _is_blocked_chat(request, connection, body):
                return BlockedChatResponse()
            return UnconnectedChatResponse()
        found = await whatsapp_person(connection, user_id)
    return WhatsAppPersonResponse(
        user_id=found.user_id,
        status=ApprovalStatus(found.status),
        needs_agreement=found.needs_agreement,
        needs_terms=found.needs_terms,
        language=found.language,
        has_web_link=found.has_web_link,
        has_email=found.has_email,
        is_deleting=found.is_deleting,
        home_currency=found.home_currency,
        time_zone=found.time_zone,
    )


@router.get("/v1/people/{user_id}/whatsapp/summary", response_model=WhatsAppSummaryResponse)
async def summary(request: Request, user_id: uuid.UUID) -> WhatsAppSummaryResponse:
    async with state_of(request).engine.begin() as connection:
        due = await first_message_summary(connection, user_id, datetime.now(UTC))
    return WhatsAppSummaryResponse(summary=due.as_json() if due else None)


@router.post("/v1/whatsapp/sign-ups", response_model=SignUpResponse)
async def sign_up(request: Request, body: SignUpBody) -> SignUpResponse:
    """`status` is joined (a new person, let in), known (the chat already has an account,
    whose acceptance is now recorded), taken (its phone is on another account, which
    connects it with a code instead), no_lid (WAHA knows no LID for the chat yet: nothing
    is kept) or blocked (D91: nothing is kept)."""
    signing = Signing(
        body.chat(), body.accepted_version, body.terms_version, body.language, body.is_terms_only
    )
    try:
        async with state_of(request).engine.begin() as connection:
            if await _is_blocked_chat(request, connection, body):
                return SignUpResponse(status=SignUpStatus.BLOCKED, user_id=None)
            signed = await sign_up_chat(connection, signing, datetime.now(UTC))
    except StaleAgreementError:
        raise stale_agreement() from None
    return SignUpResponse(status=signed.status, user_id=signed.user_id)


@router.post("/v1/people/{user_id}/whatsapp/notices", response_model=WhatsAppNoticesResponse)
async def notices(request: Request, user_id: uuid.UUID) -> WhatsAppNoticesResponse:
    """A POST, since handing them over marks them told. The terms notice comes as the whole
    message, so the service needn't know the agreement's texts or the web's address."""
    state = state_of(request)
    async with state.engine.begin() as connection:
        freeze_state = await take_freeze_notice(connection, user_id)
        fixes = await take_due_fixes(connection, user_id)
        password_changed_at = await take_password_notice(connection, user_id)
        signed_in_at = await take_signin_notice(connection, user_id)
        replies = await take_due_replies(connection, user_id)
        terms_notice = await take_whatsapp_notice(connection, user_id, state.web_url)
    due_fixes = [DueFixResponse.model_validate(fix) for fix in fixes]
    due_replies = [
        DueReplyResponse(
            reference=each.reference, kind=each.kind, reply=each.reply, reason=each.reason
        )
        for each in replies
    ]
    return WhatsAppNoticesResponse(
        freeze_state=freeze_state,
        fixes=due_fixes,
        password_changed_at=password_changed_at,
        signed_in_at=signed_in_at,
        report_replies=due_replies,
        terms_notice=terms_notice,
    )
