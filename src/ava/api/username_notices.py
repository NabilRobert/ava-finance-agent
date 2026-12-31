"""The username question's routes for Telegram's bot (D144); people never call them.

GET  /v1/username-notices/telegram   everyone on Telegram owed the question, with a suggestion
POST /v1/username-notices/asked      the bot asked them (sent, or they're gone for good)

WhatsApp's question comes with its notices (api/whatsapp_notices.py) and is marked there.
"""

import uuid
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel

from ava.api.shared import plans_start_of, state_of
from ava.people.username_notices import due_on_telegram, mark_asked

router = APIRouter()


class TelegramUsernameNoticeResponse(BaseModel):
    user_id: str
    telegram_user_id: int
    language: str | None  # Telegram's language for them; None when it never said
    suggestion: str  # a free one for the button, worked out now and never saved
    is_reminder: bool  # asked before: the weekly reminder's words, not the first notice's


class AskedBody(BaseModel):
    user_id: uuid.UUID


class AskedResponse(BaseModel):
    status: Literal["asked"]


@router.get("/v1/username-notices/telegram")
async def telegram_username_notices(request: Request) -> list[TelegramUsernameNoticeResponse]:
    async with state_of(request).engine.connect() as connection:
        owed = await due_on_telegram(
            connection, datetime.now(UTC), starts_on=plans_start_of(request)
        )
    return [
        TelegramUsernameNoticeResponse(
            user_id=str(each.user_id),
            telegram_user_id=each.telegram_user_id,
            language=each.language,
            suggestion=each.question.suggestion,
            is_reminder=each.question.is_reminder,
        )
        for each in owed
    ]


@router.post("/v1/username-notices/asked")
async def username_asked(request: Request, body: AskedBody) -> AskedResponse:
    async with state_of(request).engine.begin() as connection:
        await mark_asked(connection, body.user_id, datetime.now(UTC))
    return AskedResponse(status="asked")
