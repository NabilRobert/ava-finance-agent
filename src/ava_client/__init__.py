"""The front ends' way into Ava: Ava's HTTP API with the caller key, and nothing else (D19).

Each call names the person by Ava's user id; the bot learns that id from
Ava the first time a Telegram account writes, and keeps it in memory.
"""

import json
import uuid
from collections.abc import AsyncGenerator
from dataclasses import dataclass
from typing import Any

import httpx


@dataclass(frozen=True)
class Person:
    user_id: str
    status: str  # pending, approved or declined (D23)
    is_new: bool


class AvaClient:
    def __init__(self, http: httpx.AsyncClient, caller_key: str) -> None:
        self._http = http
        self._caller_key = caller_key

    def _headers(self, with_idempotency: bool = True) -> dict[str, str]:
        headers = {"X-Caller-Key": self._caller_key}
        if with_idempotency:
            headers["Idempotency-Key"] = str(uuid.uuid4())
        return headers

    async def person(
        self, telegram_user_id: int, display_name: str, username: str | None
    ) -> Person:
        body = {
            "telegram_user_id": telegram_user_id,
            "display_name": display_name,
            "username": username,
        }
        response = await self._http.post(
            "/v1/people/telegram", json=body, headers=self._headers(False)
        )
        response.raise_for_status()
        data = response.json()
        return Person(data["user_id"], data["status"], data["is_new"])

    async def draft(self, user_id: str, text: str) -> dict[str, Any]:
        body = {"user_id": user_id, "text": text}
        response = await self._http.post("/v1/entries/drafts", json=body, headers=self._headers())
        return response.json()

    async def confirm(
        self, user_id: str, draft_id: str, amount_minor: int | None = None
    ) -> dict[str, Any]:
        body: dict[str, Any] = {"user_id": user_id}
        if amount_minor is not None:
            body["amount_minor"] = amount_minor
        path = f"/v1/entries/drafts/{draft_id}/confirm"
        response = await self._http.post(path, json=body, headers=self._headers())
        return response.json()

    async def discard(self, user_id: str, draft_id: str) -> bool:
        response = await self._http.delete(
            f"/v1/entries/drafts/{draft_id}",
            params={"user_id": user_id},
            headers=self._headers(False),
        )
        return response.is_success

    async def ask(self, user_id: str, question: str) -> AsyncGenerator[dict[str, Any]]:
        """The answer's events as they stream: text pieces, then done or error (or a refusal)."""
        body = {"user_id": user_id, "question": question}
        async with self._http.stream(
            "POST", "/v1/questions", json=body, headers=self._headers()
        ) as response:
            if response.headers.get("content-type", "").startswith("application/json"):
                yield json.loads(await response.aread())
                return
            async for line in response.aiter_lines():
                if line:
                    yield json.loads(line)

    async def attach(self, user_id: str, entry: dict[str, Any], photo: bytes) -> dict[str, Any]:
        form = {
            "user_id": user_id,
            "document_type": "receipt",
            "entry_id": entry["entry_id"],
            "transaction_name": entry["transaction_name"],
            "amount_minor": str(entry["amount_minor"]),
            "currency": entry["currency"],
            "occurred_on": entry["occurred_on"],
        }
        files = {"file": ("photo.jpg", photo, "image/jpeg")}
        response = await self._http.post(
            "/v1/attachments", data=form, files=files, headers=self._headers()
        )
        return response.json()

    async def delete_me(self, user_id: str) -> dict[str, Any]:
        body = {"owner_kind": "user", "owner_id": user_id}
        response = await self._http.post("/v1/deletions", json=body, headers=self._headers(False))
        return response.json()

    async def undo_delete(self, user_id: str) -> bool:
        response = await self._http.delete(
            f"/v1/deletions/user/{user_id}", headers=self._headers(False)
        )
        return response.is_success
