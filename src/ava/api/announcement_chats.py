"""An announcement's chat messages, for the bot (D142). People never call these.

GET  /v1/announcements/telegram    the oldest Telegram messages waiting, at most a page
POST /v1/announcements/claim       mark one person's message sent before sending it
POST /v1/announcements/gone        a claimed one whose chat is gone for good
POST /v1/announcements/give-back   a claimed one Telegram refused, waiting again

Claiming first means Yosan failing after a send can't make the bot send it twice
(bell/telegram_claims.py). WhatsApp's come with the next reply, through the WhatsApp
notices (api/whatsapp_notices.py).
"""

import uuid
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel

from ava.api.shared import plans_start_of, state_of
from ava.bell.deliveries import ChatAnnouncement, telegram_due
from ava.bell.telegram_claims import claim, give_back, mark_gone
from ava.bell.vocabulary import AnnouncementKind, TextLanguage

router = APIRouter(prefix="/v1/announcements")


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


class ClaimBody(BaseModel):
    """One person's message of one announcement."""

    announcement_id: uuid.UUID
    user_id: uuid.UUID


class ClaimResponse(BaseModel):
    is_claimed: bool  # False: no longer waiting or owed, so the bot doesn't send it


class SettledResponse(BaseModel):
    status: Literal["gone", "given_back"]
    is_changed: bool  # False: it wasn't claimed, so nothing changed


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
        due = await telegram_due(connection, datetime.now(UTC), starts_on=plans_start_of(request))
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


@router.post("/claim")
async def announcement_claim(request: Request, body: ClaimBody) -> ClaimResponse:
    async with state_of(request).engine.begin() as connection:
        is_claimed = await claim(
            connection,
            body.announcement_id,
            body.user_id,
            datetime.now(UTC),
            starts_on=plans_start_of(request),
        )
    return ClaimResponse(is_claimed=is_claimed)


@router.post("/gone")
async def announcement_gone(request: Request, body: ClaimBody) -> SettledResponse:
    async with state_of(request).engine.begin() as connection:
        is_changed = await mark_gone(connection, body.announcement_id, body.user_id)
    return SettledResponse(status="gone", is_changed=is_changed)


@router.post("/give-back")
async def announcement_give_back(request: Request, body: ClaimBody) -> SettledResponse:
    async with state_of(request).engine.begin() as connection:
        is_changed = await give_back(connection, body.announcement_id, body.user_id)
    return SettledResponse(status="given_back", is_changed=is_changed)
