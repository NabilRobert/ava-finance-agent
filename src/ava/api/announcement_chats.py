"""An announcement's chat messages, for the bot (D142). People never call these.

GET  /v1/announcements/telegram   the oldest Telegram messages waiting, at most a page
POST /v1/announcements/told       these people were told one (sent), or can't be (gone)

WhatsApp's come with the next reply, through the WhatsApp notices (api/whatsapp_notices.py).
Each person is marked as soon as their message went, so a restart sends nobody twice.
"""

import uuid
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

from ava.api.shared import state_of
from ava.bell.deliveries import ChatAnnouncement, mark_told, telegram_due
from ava.bell.vocabulary import AnnouncementKind, DeliveryOutcome, TextLanguage

router = APIRouter(prefix="/v1/announcements")
MAX_TOLD_AT_ONCE = 100  # a page of due messages, with room to spare


class ChatAnnouncementResponse(BaseModel):
    """One message to one person: the text in the language they get it in."""

    announcement_id: uuid.UUID
    kind: AnnouncementKind
    language: TextLanguage  # the person's own, for the chat's own words
    title: str
    body: str


class TelegramAnnouncementResponse(ChatAnnouncementResponse):
    user_id: uuid.UUID
    telegram_user_id: int


class ToldBody(BaseModel):
    announcement_id: uuid.UUID
    user_ids: list[uuid.UUID] = Field(min_length=1, max_length=MAX_TOLD_AT_ONCE)
    outcome: DeliveryOutcome


class ToldResponse(BaseModel):
    status: Literal["told"]
    marked: int  # how many were still waiting


def chat_shown(item: ChatAnnouncement) -> ChatAnnouncementResponse:
    return ChatAnnouncementResponse(
        announcement_id=item.announcement_id,
        kind=item.kind,
        language=item.language,
        title=item.text.title,
        body=item.text.body,
    )


@router.get("/telegram")
async def telegram_announcements(request: Request) -> list[TelegramAnnouncementResponse]:
    async with state_of(request).engine.connect() as connection:
        due = await telegram_due(connection, datetime.now(UTC))
    shown: list[TelegramAnnouncementResponse] = []
    for item in due:
        if item.telegram_user_id is None:  # telegram_due reads only those with Telegram
            continue
        shown.append(
            TelegramAnnouncementResponse(
                **chat_shown(item).model_dump(),
                user_id=item.user_id,
                telegram_user_id=item.telegram_user_id,
            )
        )
    return shown


@router.post("/told")
async def announcement_told(request: Request, body: ToldBody) -> ToldResponse:
    async with state_of(request).engine.begin() as connection:
        marked = await mark_told(
            connection, body.announcement_id, body.user_ids, body.outcome, datetime.now(UTC)
        )
    return ToldResponse(status="told", marked=marked)
