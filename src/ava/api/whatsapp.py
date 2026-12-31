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
The notices owed to a WhatsApp-only person are in whatsapp_notices.py.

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
from ava.agreement.registration import StaleAgreementError
from ava.api.agreement import stale_agreement
from ava.api.shared import AvaState, CallerKey, plans_start_of, refusal_of, state_of
from ava.api.whatsapp_models import (
    BlockedChatResponse,
    ChatPersonResponse,
    ClaimResponse,
    ConfirmationResponse,
    ConnectCodeResponse,
    DisconnectedResponse,
    OwnerTelegramResponse,
    SignUpResponse,
    UnconnectedChatResponse,
    WhatsAppChatResponse,
    WhatsAppConnectionResponse,
    WhatsAppPersonResponse,
    WhatsAppSummaryResponse,
)
from ava.deletion.blocked_list import is_blocked_whatsapp
from ava.metadata.vocabulary import ApprovalStatus
from ava.offered_languages import offered_or_fallback
from ava.plans.free_month_list import note_if_free_month_used
from ava.request.gates import Admission
from ava.whatsapp.confirm import (
    Disconnected,
    MoveHeld,
    confirm_connect,
    connection_of,
    disconnect,
)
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
from ava.whatsapp.move import finish_move, is_move_waiting
from ava.whatsapp.people import first_message_summary, whatsapp_person
from ava.whatsapp.signup import Signing, SignUpStatus, sign_up_chat

router = APIRouter()
NOT_FOUND = 404
ONLY_WAY_IN = "WhatsApp is this account's only way in: add an email before disconnecting it"
ONLY_CHAT = "WhatsApp is this account's only chat: move it to another number instead"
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
            connection,
            Admission(caller_key, None, user_id, None),
            "correct",
            starts_on=plans_start_of(request),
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
        is_waiting = await is_move_waiting(connection, user_id, datetime.now(UTC))
    chat = _chat(state_of(request))
    return WhatsAppConnectionResponse(
        is_on=chat.is_on,
        chat_link=chat.chat_link,
        connected_at=found.connected_at.isoformat() if found else None,
        is_only_way_in=found is not None and found.is_only_way_in,
        is_only_chat=found is not None and found.is_only_chat,
        is_move_waiting=is_waiting,
        operator_contact=state_of(request).operator.contact,
    )


@router.delete("/v1/people/{user_id}/whatsapp", response_model=DisconnectedResponse)
async def remove_connection(request: Request, user_id: uuid.UUID) -> DisconnectedResponse:
    async with state_of(request).engine.begin() as connection:
        outcome = await disconnect(connection, user_id)
    if outcome is Disconnected.NOT_CONNECTED:
        raise HTTPException(status_code=NOT_FOUND, detail="no WhatsApp is connected")
    if outcome is Disconnected.ONLY_WAY_IN:
        raise HTTPException(status_code=409, detail=ONLY_WAY_IN)
    if outcome is Disconnected.ONLY_CHAT:
        raise HTTPException(status_code=409, detail=ONLY_CHAT)
    return DisconnectedResponse()


async def _is_blocked_chat(request: Request, connection: AsyncConnection, body: ChatBody) -> bool:
    """Whether this chat's WhatsApp id or phone belonged to a blocked person the purge
    deleted (D91): they hear nothing, and can neither sign up nor connect again."""
    master_key = state_of(request).keys.master_key
    return await is_blocked_whatsapp(connection, master_key, body.whatsapp_id, body.phone)


@router.post("/v1/whatsapp/claims", response_model=ClaimResponse)
async def claim(request: Request, body: ClaimBody) -> ClaimResponse:
    """`status` ask, unknown, taken, no_lid (WAHA knows no LID for the chat yet: nothing is
    kept, send again later), moved (the account's own WhatsApp sent the code of a move it
    held: the new chat took its place) or blocked (the service stays silent)."""
    state = state_of(request)
    master_key = state.keys.master_key
    now = datetime.now(UTC)
    async with state.engine.begin() as connection:
        if await _is_blocked_chat(request, connection, body):
            return ClaimResponse(status=ClaimStatus.BLOCKED, account=None)
        if await finish_move(connection, master_key, body.code, body.chat(), now) is not None:
            return ClaimResponse(status=ClaimStatus.MOVED, account=None)
        claimed = await claim_connect_code(connection, master_key, body.code, body.chat(), now)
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
        if connected is not None and not isinstance(connected, MoveHeld):  # D160
            await note_if_free_month_used(connection, state.keys.master_key, connected.user_id, now)
    if connected is None:
        raise HTTPException(status_code=GONE, detail="no code waits for this chat's YA")
    if isinstance(connected, MoveHeld):
        contact = state.operator.contact
        return ConfirmationResponse(
            status="move_held",
            user_id=connected.user_id,
            is_newcomer=False,
            operator_contact=contact,
        )
    return ConfirmationResponse(
        status="connected",
        user_id=connected.user_id,
        is_newcomer=connected.is_newcomer,
        owner_telegram=OwnerTelegramResponse.of(connected.owner_telegram),
    )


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
        is_deleting=found.is_deleting,
        home_currency=found.home_currency,
        time_zone=found.time_zone,
        today=found.today,
    )


@router.get("/v1/people/{user_id}/whatsapp/summary", response_model=WhatsAppSummaryResponse)
async def summary(request: Request, user_id: uuid.UUID) -> WhatsAppSummaryResponse:
    async with state_of(request).engine.begin() as connection:
        due = await first_message_summary(
            connection, user_id, datetime.now(UTC), starts_on=plans_start_of(request)
        )
    return WhatsAppSummaryResponse(summary=due.as_json() if due else None)


@router.post("/v1/whatsapp/sign-ups", response_model=SignUpResponse)
async def sign_up(request: Request, body: SignUpBody) -> SignUpResponse:
    """`status` is joined (a new person, let in), known (the chat already has an account,
    whose acceptance is now recorded), taken (its phone is on another account, which
    connects it with a code instead), no_lid (WAHA knows no LID for the chat yet: nothing
    is kept) or blocked (D91: nothing is kept)."""
    signing = Signing(
        body.chat(),
        body.accepted_version,
        body.terms_version,
        offered_or_fallback(body.language),  # an old summary in Japanese saves English (D154)
        body.is_terms_only,
    )
    try:
        async with state_of(request).engine.begin() as connection:
            if await _is_blocked_chat(request, connection, body):
                return SignUpResponse(status=SignUpStatus.BLOCKED, user_id=None)
            signed = await sign_up_chat(connection, signing, datetime.now(UTC))
            master_key = state_of(request).keys.master_key
            await note_if_free_month_used(connection, master_key, signed.user_id, datetime.now(UTC))
    except StaleAgreementError:
        raise stale_agreement() from None
    return SignUpResponse(status=signed.status, user_id=signed.user_id)
