"""The "Not me" under Telegram's notice that a WhatsApp joined the account (bug 138d).

POST /v1/people/{user_id}/whatsapp/not-me   the bot: that WhatsApp out, every session ended

The notice itself goes from the WhatsApp service as the "YA" connects the chat (Ava's
confirmation names the owner's Telegram: ava/whatsapp/owner_telegram.py).
"""

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from ava.api.shared import state_of
from ava.whatsapp.owner_telegram import NotMeOutcome, disconnect_after_not_me

router = APIRouter()
NO_PERSON = "no Yosan account with that id"


class WhatsAppNotMeBody(BaseModel):
    connection_mark: int = Field(ge=0)  # the notice's connection, from its button


class WhatsAppNotMeResponse(BaseModel):
    outcome: NotMeOutcome


@router.post("/v1/people/{user_id}/whatsapp/not-me", response_model=WhatsAppNotMeResponse)
async def not_me(
    request: Request, user_id: uuid.UUID, body: WhatsAppNotMeBody
) -> WhatsAppNotMeResponse:
    async with state_of(request).engine.begin() as connection:
        outcome = await disconnect_after_not_me(
            connection, user_id, body.connection_mark, datetime.now(UTC)
        )
    if outcome is None:
        raise HTTPException(status_code=404, detail=NO_PERSON)
    return WhatsAppNotMeResponse(outcome=outcome)
