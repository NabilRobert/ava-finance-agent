"""Ava's WhatsApp routes (D69-D71), behind the caller key like every route.

For the web and the bot, about a signed-in person:
POST   /v1/people/{user_id}/whatsapp/codes   a connect code, Yosan's number and a wa.me link
GET    /v1/people/{user_id}/whatsapp         whether WhatsApp is on, and when it connected
DELETE /v1/people/{user_id}/whatsapp         disconnect it

For the WhatsApp service, about a chat:
POST   /v1/whatsapp/claims                   "HUBUNGKAN <code>": whose account, masked
POST   /v1/whatsapp/confirmations            "YA": connect the chat that claimed a code
POST   /v1/whatsapp/people                   the person behind a chat (moving it onto its LID)
GET    /v1/people/{user_id}/whatsapp/summary yesterday's summary for a WhatsApp-only person (W6)

No route returns the phone number: the admin never sees it, and the person needn't.
"""

import uuid
from dataclasses import asdict
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from ava.api_shared import CallerKey, refusal_of, state_of
from ava.gates import Admission
from ava.whatsapp_confirm import confirm_connect, connected_at, disconnect, is_signing_up
from ava.whatsapp_connect import (
    CODE_DIGITS,
    CONNECT_CODE_LIFETIME,
    WhatsAppChat,
    claim_connect_code,
    create_connect_code,
    find_chat_owner,
)
from ava.whatsapp_people import first_message_summary, whatsapp_person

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


def _whatsapp_off() -> HTTPException:
    return HTTPException(
        status_code=NOT_FOUND, detail="WhatsApp is off: AVA_WHATSAPP_NUMBER is unset"
    )


@router.post("/v1/people/{user_id}/whatsapp/codes", response_model=None)
async def new_code(
    request: Request, user_id: uuid.UUID, caller_key: CallerKey = None
) -> dict[str, Any] | JSONResponse:
    """For someone let in (approved, the agreement accepted, no deletion waiting), or a web
    sign-up waiting for its first chat (D87)."""
    state = state_of(request)
    if state.whatsapp_number is None:
        raise _whatsapp_off()
    async with state.engine.begin() as connection:
        refusal = await refusal_of(connection, Admission(caller_key, None, user_id, None))
        if refusal is not None and not await is_signing_up(connection, user_id):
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


@router.post("/v1/whatsapp/claims")
async def claim(request: Request, body: ClaimBody) -> dict[str, Any]:
    async with state_of(request).engine.begin() as connection:
        claimed = await claim_connect_code(connection, body.code, body.chat(), datetime.now(UTC))
    return {"status": claimed.status.value, "account": claimed.account}


@router.post("/v1/whatsapp/confirmations")
async def confirm(request: Request, body: ChatBody) -> dict[str, Any]:
    """`is_newcomer` when this "YA" let a web sign-up in (D87): the service tells the admin."""
    async with state_of(request).engine.begin() as connection:
        confirmed = await confirm_connect(connection, body.whatsapp_id, datetime.now(UTC))
    if confirmed is None:
        raise HTTPException(status_code=GONE, detail="no code waits for this chat's YA")
    return {
        "status": "connected",
        "user_id": str(confirmed.user_id),
        "is_newcomer": confirmed.is_newcomer,
        "account": confirmed.account,
    }


@router.post("/v1/whatsapp/people")
async def person(request: Request, body: ChatBody) -> dict[str, Any]:
    """`user_id` null for a chat no account has connected."""
    async with state_of(request).engine.begin() as connection:
        user_id = await find_chat_owner(connection, body.chat())
        if user_id is None:
            return {"user_id": None}
        found = await whatsapp_person(connection, user_id)
    return {**asdict(found), "user_id": str(found.user_id)}


@router.get("/v1/people/{user_id}/whatsapp/summary")
async def summary(request: Request, user_id: uuid.UUID) -> dict[str, Any]:
    async with state_of(request).engine.begin() as connection:
        due = await first_message_summary(connection, user_id, datetime.now(UTC))
    return {"summary": due.as_json() if due else None}
