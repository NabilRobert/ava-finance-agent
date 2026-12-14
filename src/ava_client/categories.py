"""People's own categories through Yosan's API (D60), for the bot's 🏷️ buttons and its
"➕ Kategori baru". Kept apart from AvaClient, which is at its size limit; it uses the
client's own `call`, so the caller key and a fresh idempotency key go with every request.
"""

from typing import Any

from ava_client import AvaClient


class Categories:
    def __init__(self, client: AvaClient) -> None:
        self._client = client

    async def own_names(self, user_id: str, direction: str) -> list[str]:
        """The person's own categories for this direction, in Yosan's order."""
        response = await self._client.call("GET", "/v1/categories", params={"user_id": user_id})
        custom: list[dict[str, Any]] = response.json().get("custom", [])
        return [each["name"] for each in custom if each["direction"] == direction]

    async def add(self, user_id: str, name: str, direction: str) -> dict[str, Any]:
        """{"status": "added", "category": {...}}, or {"detail": <why not>}. Yosan picks
        the look: the next colour in turn and the tag icon."""
        body = {"user_id": user_id, "name": name, "direction": direction}
        response = await self._client.call("POST", "/v1/categories", body=body)
        return response.json()
