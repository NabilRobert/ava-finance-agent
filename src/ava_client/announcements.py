"""An announcement's Telegram messages through Yosan's API (D142): those waiting, claiming
one before it is sent, and correcting a claim that turned out wrong. Each `…Json` mirrors
the Pydantic model of the same name in `ava/api/announcement_chats.py`. WhatsApp's come
with its notices (whatsapp_notices.py)."""

from typing import Literal, TypedDict

import httpx

from ava_client import AvaClient

type AnnouncementKindName = Literal["small", "big", "maintenance"]


class ChatAnnouncementJson(TypedDict):
    announcement_id: str
    kind: AnnouncementKindName
    language: Literal["id", "en", "ja"]  # the person's own
    title: str  # in the language they get it in, by the fallback
    body: str


class TelegramAnnouncementJson(ChatAnnouncementJson):
    user_id: str
    telegram_user_id: int


class ClaimJson(TypedDict):
    is_claimed: bool


class Announcements:
    def __init__(self, client: AvaClient) -> None:
        self._client = client

    async def due_on_telegram(self) -> list[TelegramAnnouncementJson]:
        """The oldest waiting, a page at most; raises on a failure."""
        response = await self._client.call("GET", "/v1/announcements/telegram")
        response.raise_for_status()
        return response.json()

    async def claim(self, announcement_id: str, user_id: str) -> bool:
        """Marks it sent before sending; False: don't send it. Raises on a failure."""
        response = await self._post("claim", announcement_id, user_id)
        shown: ClaimJson = response.json()
        return shown["is_claimed"]

    async def gone(self, announcement_id: str, user_id: str) -> None:
        await self._post("gone", announcement_id, user_id)

    async def give_back(self, announcement_id: str, user_id: str) -> None:
        await self._post("give-back", announcement_id, user_id)

    async def _post(self, action: str, announcement_id: str, user_id: str) -> httpx.Response:
        body = {"announcement_id": announcement_id, "user_id": user_id}
        response = await self._client.call("POST", f"/v1/announcements/{action}", body=body)
        response.raise_for_status()
        return response
