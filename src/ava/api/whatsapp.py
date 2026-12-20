"""Ava's WhatsApp routes (D69-D71), behind the caller key like every route.

For the web and the bot, about a signed-in person:
POST   /v1/people/{user_id}/whatsapp/codes   a connect code, Yosan's number and a wa.me link
GET    /v1/people/{user_id}/whatsapp         whether WhatsApp is on, and when it connected
DELETE /v1/people/{user_id}/whatsapp         disconnect it

For the WhatsApp service, about a chat:
POST   /v1/whatsapp/claims                   "HUBUNGKAN <code>": whose account, masked
POST   /v1/whatsapp/confirmations            "YA": connect the chat that claimed a code
POST   /v1/whatsapp/people                   the person behind a chat (moving it onto its LID)
POST   /v1/whatsapp/sign-ups                 "setuju": a stranger's account opens, or a
                                             connected person's newer agreement is accepted (D89)
GET    /v1/people/{user_id}/whatsapp/summary yesterday's summary for a WhatsApp-only person (W6)
POST   /v1/people/{user_id}/whatsapp/notices the admin's fixes and a password change owed to
                                          them, now told (D89, D92)

No route returns the phone number: the admin never sees it, and the person needn't.
"""

import uuid
from dataclasses import asdict
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.agreement import Language
from ava.agreement.registration import StaleAgreementError
from ava.api.agreement import stale_agreement
from ava.api.shared import CallerKey, refusal_of, state_of
from ava.deletion.blocked_list import is_blocked_whatsapp
from ava.gates import Admission
from ava.metadata.vocabulary import ApprovalStatus
from ava.signin.password_notices import take_password_notice
from ava.whatsapp.connect import (
    CODE_DIGITS,
    CONNECT_CODE_LIFETIME,
    ClaimStatus,
    WhatsAppChat,
    claim_connect_code,
    confirm_connect,
    connected_at,
    create_connect_code,
    disconnect,
    find_chat_owner,
)
from ava.whatsapp.notices import take_due_fixes
from ava.whatsapp.people import first_message_summary, whatsapp_person
from ava.whatsapp.signup import Signing, SignUpStatus, sign_up_chat

router = APIRouter()
NOT_FOUND = 404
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


def _whatsapp_off() -> HTTPException:
    return HTTPException(
        status_code=NOT_FOUND, detail="WhatsApp is off: AVA_WHATSAPP_NUMBER is unset"
    )


@router.post("/v1/people/{user_id}/whatsapp/codes", response_model=None)
async def new_code(
    request: Request, user_id: uuid.UUID, caller_key: CallerKey = None
) -> dict[str, Any] | JSONResponse:
    """Only for someone let in: approved, the agreement accepted, no deletion waiting."""
    state = state_of(request)
    if state.whatsapp_number is None:
        raise _whatsapp_off()
    async with state.engine.begin() as connection:
        refusal = await refusal_of(connection, Admission(caller_key, None, user_id, None))
        if refusal is not None:
            return refusal
        code = await create_connect_code(connection, user_id, datetime.now(UTC))
    return {
        "code": code.code,
        "message": code.message,
        "expires_at": code.expires_at.isoformat(),
        "minutes": int(CONNECT_CODE_LIFETIME.total_seconds() // SECONDS_PER_MINUTE),
        "number": state.whatsapp_number,
        "link": code.chat_link(state.whatsapp_number),
    }


@router.get("/v1/people/{user_id}/whatsapp")
async def read_connection(request: Request, user_id: uuid.UUID) -> dict[str, Any]:
    state = state_of(request)
    async with state.engine.connect() as connection:
        since = await connected_at(connection, user_id)
    return {
        "is_on": state.whatsapp_number is not None,
        "connected_at": since.isoformat() if since else None,
    }


@router.delete("/v1/people/{user_id}/whatsapp")
async def remove_connection(request: Request, user_id: uuid.UUID) -> dict[str, str]:
    async with state_of(request).engine.begin() as connection:
        if not await disconnect(connection, user_id):
            raise HTTPException(status_code=NOT_FOUND, detail="no WhatsApp is connected")
    return {"status": "disconnected"}


async def _is_blocked_chat(request: Request, connection: AsyncConnection, body: ChatBody) -> bool:
    """Whether this chat's WhatsApp id or phone belonged to a blocked person the purge
    deleted (D91): they hear nothing, and can neither sign up nor connect again."""
    master_key = state_of(request).keys.master_key
    return await is_blocked_whatsapp(connection, master_key, body.whatsapp_id, body.phone)


@router.post("/v1/whatsapp/claims")
async def claim(request: Request, body: ClaimBody) -> dict[str, Any]:
    """`status` ask, unknown, taken, or blocked (the service stays silent)."""
    async with state_of(request).engine.begin() as connection:
        if await _is_blocked_chat(request, connection, body):
            return {"status": ClaimStatus.BLOCKED.value, "account": None}
        claimed = await claim_connect_code(connection, body.code, body.chat(), datetime.now(UTC))
    return {"status": claimed.status.value, "account": claimed.account}


@router.post("/v1/whatsapp/confirmations")
async def confirm(request: Request, body: ChatBody) -> dict[str, str]:
    async with state_of(request).engine.begin() as connection:
        is_blocked = await _is_blocked_chat(request, connection, body)
        now = datetime.now(UTC)
        user_id = None if is_blocked else await confirm_connect(connection, body.chat(), now)
    if user_id is None:
        raise HTTPException(status_code=GONE, detail="no code waits for this chat's YA")
    return {"status": "connected", "user_id": str(user_id)}


@router.post("/v1/whatsapp/people")
async def person(request: Request, body: ChatBody) -> dict[str, Any]:
    """`user_id` null for a chat no account has connected; `status` declined with it when the
    chat belonged to a blocked person (D91), so the service says nothing, as to anyone
    blocked."""
    async with state_of(request).engine.begin() as connection:
        user_id = await find_chat_owner(connection, body.chat())
        if user_id is None:
            if await _is_blocked_chat(request, connection, body):
                return {"user_id": None, "status": ApprovalStatus.DECLINED.value}
            return {"user_id": None}
        found = await whatsapp_person(connection, user_id)
    return {**asdict(found), "user_id": str(found.user_id)}


@router.get("/v1/people/{user_id}/whatsapp/summary")
async def summary(request: Request, user_id: uuid.UUID) -> dict[str, Any]:
    async with state_of(request).engine.begin() as connection:
        due = await first_message_summary(connection, user_id, datetime.now(UTC))
    return {"summary": due.as_json() if due else None}


@router.post("/v1/whatsapp/sign-ups")
async def sign_up(request: Request, body: SignUpBody) -> dict[str, Any]:
    """`status` is joined (a new person, let in), known (the chat already has an account,
    whose acceptance is now recorded), taken (its phone is on another account, which
    connects it with a code instead) or blocked (D91: nothing is kept)."""
    signing = Signing(body.chat(), body.accepted_version, body.terms_version, body.language)
    try:
        async with state_of(request).engine.begin() as connection:
            if await _is_blocked_chat(request, connection, body):
                return {"status": SignUpStatus.BLOCKED.value, "user_id": None}
            signed = await sign_up_chat(connection, signing, datetime.now(UTC))
    except StaleAgreementError:
        raise stale_agreement() from None
    user_id = None if signed.user_id is None else str(signed.user_id)
    return {"status": signed.status.value, "user_id": user_id}


class FieldChangeResponse(BaseModel):
    """One field the admin fixed: its value before and after (an amount in minor units, a
    date or time as text, a name or category)."""

    before: str | int | None  # None: the field was empty before the fix (no note, no time)
    after: str | int | None  # None: the fix emptied the field


class DueFixResponse(BaseModel):
    """An admin's fix to one of the person's entries, named as the entry is."""

    transaction_name: str
    currency: str
    changes: dict[str, FieldChangeResponse]


class WhatsAppNoticesResponse(BaseModel):
    """What a WhatsApp-only person is owed with their next reply, now marked told."""

    fixes: list[DueFixResponse]
    # When their password was changed on the web (D92); None when no change is owed.
    password_changed_at: datetime | None


@router.post("/v1/people/{user_id}/whatsapp/notices", response_model=WhatsAppNoticesResponse)
async def notices(request: Request, user_id: uuid.UUID) -> WhatsAppNoticesResponse:
    """A POST, since handing them over marks them told."""
    async with state_of(request).engine.begin() as connection:
        fixes = await take_due_fixes(connection, user_id)
        password_changed_at = await take_password_notice(connection, user_id)
    due_fixes = [DueFixResponse.model_validate(fix) for fix in fixes]
    return WhatsAppNoticesResponse(fixes=due_fixes, password_changed_at=password_changed_at)
