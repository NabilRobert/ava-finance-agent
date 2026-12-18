"""The Google Sheet through Yosan's API (A6a, D62): its opt-in, connecting a sheet, the buttons
on a connected one (the Catatan tabs' switch among them, sheet 2.1), and the losses the bot
tells once.

Kept apart from AvaClient, like Holdings; it uses the client's own `call`, so the caller key
and a fresh idempotency key go with every request. Yosan's answers come back as they are:
the bot reads `status`, `problem` and `detail` from them.
"""

from typing import Any

from ava_client import AvaClient


class Sheet:
    def __init__(self, client: AvaClient) -> None:
        self._client = client

    async def _json(
        self,
        method: str,
        path: str,
        body: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        response = await self._client.call(method, path, body=body, params=params)
        return {"http_status": response.status_code, **response.json()}

    async def notice(self, language: str) -> dict[str, Any]:
        return await self._json("GET", "/v1/sheet/notice", params={"language": language})

    async def state(self, user_id: str) -> dict[str, Any]:
        """Assets on, the sheet agreed, Yosan's address and the connection (or None)."""
        return await self._json("GET", f"/v1/people/{user_id}/sheet")

    async def switch(self, user_id: str, is_on: bool, notice_version: int) -> dict[str, Any]:
        body = {"is_on": is_on, "notice_version": notice_version, "channel": "bot"}
        return await self._json("POST", f"/v1/people/{user_id}/sheet/choice", body)

    async def entries_notice(self, language: str) -> dict[str, Any]:
        return await self._json("GET", "/v1/sheet/entries-notice", params={"language": language})

    async def switch_entries(
        self, user_id: str, is_on: bool, notice_version: int
    ) -> dict[str, Any]:
        """The Catatan and Per bulan tabs on (under the notice shown) or off."""
        body = {"is_on": is_on, "notice_version": notice_version, "channel": "bot"}
        return await self._json("POST", f"/v1/people/{user_id}/sheet/entries", body)

    async def new_code(self, user_id: str) -> dict[str, Any]:
        return await self._json("POST", f"/v1/people/{user_id}/sheet/code")

    async def check(self, user_id: str, link: str) -> dict[str, Any]:
        """A Telegram connect: no theme (FF4) and the person's own language."""
        return await self._json("POST", f"/v1/people/{user_id}/sheet/check", {"link": link})

    async def refresh(self, user_id: str) -> dict[str, Any]:
        return await self._json("POST", f"/v1/people/{user_id}/sheet/refresh")

    async def set_language(self, user_id: str, language: str) -> dict[str, Any]:
        return await self._json("PATCH", f"/v1/people/{user_id}/sheet", {"language": language})

    async def retry(self, user_id: str) -> dict[str, Any]:
        return await self._json("POST", f"/v1/people/{user_id}/sheet/retry")

    async def lost(self) -> list[dict[str, Any]]:
        """Every lost sheet not yet told, with the person's Telegram id and language."""
        return (await self._json("GET", "/v1/sheet/lost"))["sheets"]

    async def told(self, user_id: str, lost_at: str) -> None:
        await self._json("POST", f"/v1/people/{user_id}/sheet/lost-told", {"lost_at": lost_at})
