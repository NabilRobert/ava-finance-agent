"""Holdings through Yosan's API (D51, D54, D55): the opt-in, holding drafts and the worth.

Kept apart from AvaClient, which is at its size limit; it uses the client's own `call`,
so the caller key and a fresh idempotency key go with every request.
"""

from typing import Any

from ava_client import AvaClient


class Holdings:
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
        return response.json()

    async def notice(self, language: str) -> dict[str, Any]:
        """The assets notice's current version and text."""
        return await self._json("GET", "/v1/assets/notice", params={"language": language})

    async def is_on(self, user_id: str) -> bool:
        return bool((await self._json("GET", f"/v1/people/{user_id}/assets")).get("is_on"))

    async def switch(self, user_id: str, is_on: bool, notice_version: int) -> dict[str, Any]:
        body = {"is_on": is_on, "notice_version": notice_version, "channel": "bot"}
        return await self._json("POST", f"/v1/people/{user_id}/assets", body)

    async def draft(self, user_id: str, text: str) -> dict[str, Any]:
        return await self._json("POST", "/v1/holdings/drafts", {"user_id": user_id, "text": text})

    async def change(self, user_id: str, draft_id: str, **changes: Any) -> dict[str, Any]:
        """Changes a holding draft before ✅; it comes back to be confirmed again."""
        body = {"user_id": user_id, **changes}
        return await self._json("PATCH", f"/v1/holdings/drafts/{draft_id}", body)

    async def confirm(self, user_id: str, draft_id: str) -> dict[str, Any]:
        path = f"/v1/holdings/drafts/{draft_id}/confirm"
        return await self._json("POST", path, params={"user_id": user_id})

    async def discard(self, user_id: str, draft_id: str) -> dict[str, Any]:
        path = f"/v1/holdings/drafts/{draft_id}"
        return await self._json("DELETE", path, params={"user_id": user_id})

    async def worth(self, user_id: str) -> dict[str, Any]:
        return await self._json("GET", f"/v1/people/{user_id}/worth")
