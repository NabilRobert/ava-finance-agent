"""An announcement's Telegram messages through Yosan's API (D142): those waiting, and marking
people told. Each `…Json` mirrors the Pydantic model of the same name in
`ava/api/announcement_chats.py`. WhatsApp's come with its notices (whatsapp_notices.py)."""

from typing import Literal, TypedDict

from ava_client import AvaClient

type AnnouncementKindName = Literal["small", "big", "maintenance"]
type ToldOutcome = Literal["sent", "gone"]


class ChatAnnouncementJson(TypedDict):
    announcement_id: str
    kind: AnnouncementKindName
    language: Literal["id", "en", "ja"]  # the person's own
    title: str  # in the language they get it in, by the fallback
    body: str


class TelegramAnnouncementJson(ChatAnnouncementJson):
    user_id: str
    telegram_user_id: int


class Announcements:
    def __init__(self, client: AvaClient) -> None:
        self._client = client

    async def due_on_telegram(self) -> list[TelegramAnnouncementJson]:
        """The oldest waiting, a page at most; raises on a failure."""
        response = await self._client.call("GET", "/v1/announcements/telegram")
        response.raise_for_status()
        return response.json()

    async def told(self, announcement_id: str, user_id: str, outcome: ToldOutcome) -> None:
        body = {"announcement_id": announcement_id, "user_ids": [user_id], "outcome": outcome}
        response = await self._client.call("POST", "/v1/announcements/told", body=body)
        response.raise_for_status()
