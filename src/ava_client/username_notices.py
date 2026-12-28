"""The username question through Yosan's API (D144): who on Telegram is owed it, and marking
one asked. Each `…Json` mirrors the Pydantic model of the same name in
`ava/api/username_notices.py`. WhatsApp's comes with its notices (whatsapp_notices.py).
"""

from typing import TypedDict

from ava_client import AvaClient


class TelegramUsernameNoticeResponse(TypedDict):
    user_id: str
    telegram_user_id: int
    language: str | None  # Telegram's language for them; None when it never said
    suggestion: str  # a free one for the button, worked out now and never saved
    is_reminder: bool  # asked before: the weekly reminder's words, not the first notice's


class UsernameNotices:
    def __init__(self, client: AvaClient) -> None:
        self._client = client

    async def due_on_telegram(self) -> list[TelegramUsernameNoticeResponse]:
        """Everyone on Telegram owed the question; raises on a failure."""
        response = await self._client.call("GET", "/v1/username-notices/telegram")
        response.raise_for_status()
        return response.json()

    async def asked(self, user_id: str) -> None:
        response = await self._client.call(
            "POST", "/v1/username-notices/asked", body={"user_id": user_id}
        )
        response.raise_for_status()
