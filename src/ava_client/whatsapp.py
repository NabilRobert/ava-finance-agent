"""WhatsApp through Yosan's API (D69-D71): connect codes for the bot and the web, and the chat
side for the WhatsApp service.

Kept apart from AvaClient, like Sheet; it uses the client's own `call`, so the caller key and
a fresh idempotency key go with every request. Answers come back as they are, with the
HTTP status beside them, so callers read `status` and `http_status`.
"""

from typing import Any, Protocol, TypedDict

from ava_client import AvaClient


class FieldChangeJson(TypedDict):
    """One fixed field's value before and after, as Ava's FieldChangeResponse."""

    before: str | int | None
    after: str | int | None


class DueFixJson(TypedDict):
    """An admin's fix owed to the person, as Ava's DueFixResponse."""

    transaction_name: str
    currency: str
    changes: dict[str, FieldChangeJson]


class WhatsAppNoticesJson(TypedDict):
    """What a WhatsApp-only person is owed with their next reply (WhatsAppNoticesResponse)."""

    fixes: list[DueFixJson]
    password_changed_at: str | None  # ISO time of a password change on the web; None if none


class SignUpShown(Protocol):
    """What a chat was shown before "setuju": the agreement's version, the version of
    WhatsApp's clauses in the same summary (D90), and the summary's language."""

    @property
    def version(self) -> int: ...
    @property
    def terms_version(self) -> int: ...
    @property
    def language(self) -> str: ...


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

    async def confirm(self, whatsapp_id: str, phone: str | None) -> dict[str, Any]:
        """ "ya": connects the chat and accepts WhatsApp's clauses; the phone is kept now."""
        body = {"whatsapp_id": whatsapp_id, "phone": phone}
        return await self._json("POST", "/v1/whatsapp/confirmations", body)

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

    async def sign_up(self, chat: tuple[str, str | None], shown: SignUpShown) -> dict[str, Any]:
        """A "setuju" (D89) from (whatsapp id, phone): `status` joined, known or taken; 409
        when the agreement or WhatsApp's clauses shown are old."""
        whatsapp_id, phone = chat
        body = {
            "whatsapp_id": whatsapp_id,
            "phone": phone,
            "accepted_version": shown.version,
            "terms_version": shown.terms_version,
            "language": shown.language,
        }
        return await self._json("POST", "/v1/whatsapp/sign-ups", body)

    async def notices(self, user_id: str) -> WhatsAppNoticesJson:
        """The admin's fixes and a password change owed to a WhatsApp-only person, marked
        told as they come (D89, D92)."""
        response = await self._client.call("POST", f"/v1/people/{user_id}/whatsapp/notices")
        response.raise_for_status()
        due: WhatsAppNoticesJson = response.json()
        return due

    async def remove_password_after_not_me(self, user_id: str) -> None:
        """ "Not me" to a password notice (D92): every web session ends and the password is
        removed; the email stays."""
        response = await self._client.call("POST", f"/v1/people/{user_id}/password/not-me")
        response.raise_for_status()
