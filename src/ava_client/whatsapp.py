"""WhatsApp through Yosan's API (D69-D71): connect codes for the bot and the web, and the chat
side for the WhatsApp service.

Kept apart from AvaClient, like Sheet; it uses the client's own `call`, so the caller key and
a fresh idempotency key go with every request. Answers come back as they are, with the
HTTP status beside them, so callers read `status` and `http_status`.
"""

from typing import Any

from ava_client import AvaClient


class WhatsApp:
    def __init__(self, client: AvaClient) -> None:
        self._client = client

    async def _json(
        self, method: str, path: str, body: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        response = await self._client.call(method, path, body=body)
        return {"http_status": response.status_code, **response.json()}

    async def new_code(self, user_id: str) -> dict[str, Any]:
        """A connect code (6 digits, 5 minutes), Yosan's number and the wa.me link that sends
        the code; 404 while WhatsApp is off."""
        return await self._json("POST", f"/v1/people/{user_id}/whatsapp/codes")

    async def connection(self, user_id: str) -> dict[str, Any]:
        """`is_on`: Yosan has a WhatsApp number; `connected_at`: when this person connected."""
        response = await self._client.call("GET", f"/v1/people/{user_id}/whatsapp")
        response.raise_for_status()
        return response.json()

    async def claim(self, code: str, whatsapp_id: str, phone: str | None) -> dict[str, Any]:
        body = {"code": code, "whatsapp_id": whatsapp_id, "phone": phone}
        return await self._json("POST", "/v1/whatsapp/claims", body)

    async def confirm(self, whatsapp_id: str) -> dict[str, Any]:
        return await self._json("POST", "/v1/whatsapp/confirmations", {"whatsapp_id": whatsapp_id})

    async def person(self, whatsapp_id: str, phone: str | None) -> dict[str, Any]:
        """The person behind the chat; `user_id` is None when no account connected it."""
        body = {"whatsapp_id": whatsapp_id, "phone": phone}
        response = await self._client.call("POST", "/v1/whatsapp/people", body=body)
        response.raise_for_status()  # an outage raises, so WAHA sends the message again
        return response.json()

    async def first_summary(self, user_id: str) -> dict[str, Any] | None:
        """Yesterday's summary for a WhatsApp-only person, once a day; None otherwise (W6)."""
        response = await self._client.call("GET", f"/v1/people/{user_id}/whatsapp/summary")
        response.raise_for_status()
        return response.json()["summary"]

    async def sign_up(
        self, whatsapp_id: str, phone: str | None, version: int, language: str
    ) -> dict[str, Any]:
        """A "setuju" (D89): `status` joined, known or taken; 409 for an old version."""
        body = {
            "whatsapp_id": whatsapp_id,
            "phone": phone,
            "accepted_version": version,
            "language": language,
        }
        return await self._json("POST", "/v1/whatsapp/sign-ups", body)

    async def notices(self, user_id: str) -> list[dict[str, Any]]:
        """The admin's fixes owed to a WhatsApp-only person, marked told as they come (D89)."""
        response = await self._client.call("POST", f"/v1/people/{user_id}/whatsapp/notices")
        response.raise_for_status()
        return list(response.json()["fixes"])
