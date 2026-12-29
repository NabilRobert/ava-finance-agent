"""The front ends' way into Ava: Ava's HTTP API with the caller key, and nothing else (D19).

Each call names the person by Ava's user id; a front end learns that id from
Ava (`person`) the first time a Telegram account shows up. The bot uses the
named calls; the web back end mostly forwards its routes with `call`, so
Ava's answer and status code reach the browser unchanged.
"""

import json
import uuid
from collections.abc import AsyncGenerator, Mapping, Sequence
from dataclasses import dataclass
from typing import cast

import httpx

# DraftChanges, Accepting and Person are re-exported ("as"): front ends import them from here.
from ava_client.channel import CHANNEL_HEADER, CallerChannel
from ava_client.drafts import DraftChanges as DraftChanges
from ava_client.people import Accepting as Accepting
from ava_client.people import (
    AgreementJson,
    DaySummaryJson,
    DeletionRequestedJson,
    JoinJson,
    SummarySettingsJson,
    TelegramPersonJson,
)
from ava_client.people import Person as Person
from ava_client.signin import WEB_SESSION, WEB_SESSION_HEADER, SigninLink

# One field of a request body or query: what both JSON and a query string can carry.
type FieldValue = str | int | float | bool | None
type QueryParams = Mapping[str, FieldValue | Sequence[FieldValue]]
# An answer read as plain JSON: Ava's answers the client passes on without reading
# them field by field (the draft routes, the answer's stream).
type JsonObject = dict[str, object]


def json_object(value: object) -> JsonObject:
    """The fields of a JSON object; TypeError for anything else (a list, text, null)."""
    if not isinstance(value, dict):
        raise TypeError(type(value).__name__)
    # isinstance can only say dict, not its key type; a parsed JSON object's keys are text.
    return cast("JsonObject", value)


@dataclass(frozen=True)
class Upload:
    content: bytes
    filename: str = "photo.jpg"
    content_type: str = "image/jpeg"


def owned_body(
    user_id: str, business_id: str | None, **fields: FieldValue
) -> dict[str, FieldValue]:
    """A request body naming the person, and the business when they act for one."""
    body: dict[str, FieldValue] = {"user_id": user_id, **fields}
    if business_id is not None:
        body["business_id"] = business_id
    return body


class AvaClient:
    def __init__(self, http: httpx.AsyncClient, caller_key: str, channel: CallerChannel) -> None:
        self._http = http
        self._caller_key = caller_key
        self._channel = channel

    def _headers(self, with_idempotency: bool = True, key: str | None = None) -> dict[str, str]:
        """A caller's idempotency `key` makes a repeat get the first result; None: a fresh key."""
        headers = {"X-Caller-Key": self._caller_key, CHANNEL_HEADER: self._channel}
        session = WEB_SESSION.get()
        if session is not None:
            headers[WEB_SESSION_HEADER] = session
        if with_idempotency:
            headers["Idempotency-Key"] = key or str(uuid.uuid4())
        return headers

    async def call(
        self,
        method: str,
        path: str,
        *,
        body: Mapping[str, object] | None = None,
        params: QueryParams | None = None,
        extra_headers: dict[str, str] | None = None,
    ) -> httpx.Response:
        """Any Ava route, with the caller key and a fresh idempotency key."""
        headers = {**self._headers(), **(extra_headers or {})}
        return await self._http.request(method, path, json=body, params=params, headers=headers)

    async def send_file(self, path: str, upload: Upload) -> httpx.Response:
        """One file to an Ava route that takes it as the multipart field `file`, such as a
        payment proof (D133). `call` sends JSON only."""
        files = {"file": (upload.filename, upload.content, upload.content_type)}
        return await self._http.post(path, files=files, headers=self._headers())

    async def open_stream(self, path: str, params: QueryParams) -> httpx.Response:
        """A GET whose body is read as it arrives; the caller closes it (`aclose`)."""
        request = self._http.build_request(
            "GET", path, params=params, headers=self._headers(with_idempotency=False)
        )
        return await self._http.send(request, stream=True)

    async def person(
        self,
        telegram_user_id: int,
        display_name: str,
        username: str | None,
        accepting: Accepting | None = None,
        language: str | None = None,
    ) -> Person:
        """Who this account is. A newcomer is registered only when `accepting` (D35).

        `language` is Telegram's language for them, kept for the daily summary (D42)."""
        body = {
            "telegram_user_id": telegram_user_id,
            "display_name": display_name,
            "username": username,
            "accepted_version": accepting.version if accepting else None,
            "channel": accepting.channel if accepting else "bot",
            "language": language,
        }
        response = await self._http.post(
            "/v1/people/telegram", json=body, headers=self._headers(False)
        )
        response.raise_for_status()
        person_json: TelegramPersonJson = response.json()
        return Person(
            person_json["user_id"],
            person_json["status"],
            person_json["is_new"],
            person_json["needs_agreement"],
            person_json.get("needs_setup", False),
            person_json.get("chosen_language"),
        )

    async def agreement(self, language: str) -> AgreementJson:
        """The current agreement's version and text (D35)."""
        response = await self._http.get(
            "/v1/agreement", params={"language": language}, headers=self._headers(False)
        )
        response.raise_for_status()
        return response.json()

    async def draft(
        self,
        user_id: str,
        text: str,
        channel: str | None = None,
        *,
        idempotency_key: str | None = None,
        has_photo: bool = False,
    ) -> JsonObject:
        """With a `channel`, the message joins the person's Ask thread if it's an entry (D37).
        A repeated `idempotency_key` gets the first draft back, with no second categoriser call.
        `has_photo`: a photo came with it that the caller keeps until a bare amount is named;
        the named draft then says `photo_was_waiting`, so a caller that lost it can tell."""
        body: dict[str, FieldValue] = {"user_id": user_id, "text": text}
        if channel is not None:
            body["channel"] = channel
        if has_photo:
            body["has_photo"] = True
        headers = self._headers(key=idempotency_key)
        response = await self._http.post("/v1/entries/drafts", json=body, headers=headers)
        return response.json()

    async def confirm(
        self, user_id: str, draft_id: str, tips: list[str] | None = None
    ) -> JsonObject:
        """Saves the draft as it reads, with any changes made to it first. `tips` are the
        tips the chat can show under it (D152); the answer's "tip" is one of them, or None."""
        path = f"/v1/entries/drafts/{draft_id}/confirm"
        body = {"user_id": user_id, "tips": tips or []}
        response = await self._http.post(path, json=body, headers=self._headers())
        return response.json()

    async def change_draft(self, user_id: str, draft_id: str, changes: DraftChanges) -> JsonObject:
        """Changes a draft without saving it; the draft comes back to be confirmed again. A
        category chosen is remembered for next time once the draft is saved (D31)."""
        body = {"user_id": user_id, **changes}
        path = f"/v1/entries/drafts/{draft_id}"
        response = await self._http.patch(path, json=body, headers=self._headers(False))
        return response.json()

    async def discard(self, user_id: str, draft_id: str) -> JsonObject:
        """Drops a draft. A draft that's gone answers `draft_not_found`, with what became of
        it when Ava knows (`outcome`: saved or discarded, D37)."""
        response = await self._http.delete(
            f"/v1/entries/drafts/{draft_id}",
            params={"user_id": user_id},
            headers=self._headers(False),
        )
        return response.json()

    async def ask(
        self,
        user_id: str,
        question: str,
        business_id: str | None = None,
        channel: str | None = None,
        *,
        idempotency_key: str | None = None,
    ) -> AsyncGenerator[JsonObject]:
        """The answer's events as they stream: text pieces, then done or error (or a refusal).

        With a `channel`, Ava remembers the person's Ask thread and keeps the exchange (D37).
        A repeated `idempotency_key` gets the first answer's `done` event alone (its text in
        `answer`), and no model runs.
        """
        body = owned_body(user_id, business_id, question=question)
        if channel is not None:
            body["channel"] = channel
        async with self._http.stream(
            "POST", "/v1/questions", json=body, headers=self._headers(key=idempotency_key)
        ) as response:
            if response.headers.get("content-type", "").startswith("application/json"):
                yield json.loads(await response.aread())
                return
            async for line in response.aiter_lines():
                if line:
                    yield json.loads(line)

    async def attach(
        self,
        user_id: str,
        entry: Mapping[str, object],
        upload: Upload,
        business_id: str | None = None,
    ) -> httpx.Response:
        """A receipt for a saved entry. The entry's fields are JSON text already: the
        confirm's answer, or the web's form."""
        form = owned_body(
            user_id,
            business_id,
            document_type="receipt",
            entry_id=str(entry["entry_id"]),
            transaction_name=str(entry["transaction_name"]),
            amount_minor=str(entry["amount_minor"]),
            currency=str(entry["currency"]),
            occurred_on=str(entry["occurred_on"]),
        )
        files = {"file": (upload.filename, upload.content, upload.content_type)}
        return await self._http.post(
            "/v1/attachments", data=form, files=files, headers=self._headers()
        )

    async def join(
        self, user_id: str, token: str, display_name: str, username: str | None
    ) -> JoinJson:
        """Asks to join the business behind an invite link; Arthur decides (D23)."""
        body = {
            "user_id": user_id,
            "token": token,
            "display_name": display_name,
            "username": username,
        }
        response = await self._http.post(
            "/v1/businesses/join", json=body, headers=self._headers(False)
        )
        return response.json()

    async def signin_link(self, user_id: str) -> "SigninLink":
        """A one-time web sign-in link for this person (D30): the token goes in the link,
        the code under it, and the page needs both."""
        response = await self._http.post(
            f"/v1/people/{user_id}/signin-links", headers=self._headers(False)
        )
        response.raise_for_status()
        answer = response.json()
        return SigninLink(str(answer["token"]), str(answer["code"]))

    async def new_topic(self, user_id: str, channel: str) -> httpx.Response:
        """Starts Ava's memory of the person's thread afresh (D37, `/new`). The response as
        it came, so the bot can tell a frozen account (D102) from a failure."""
        body = {"user_id": user_id, "channel": channel}
        return await self._http.post("/v1/chat/topics", json=body, headers=self._headers(False))

    async def delete_me(self, user_id: str) -> DeletionRequestedJson:
        body = {"owner_kind": "user", "owner_id": user_id}
        response = await self._http.post("/v1/deletions", json=body, headers=self._headers(False))
        return response.json()

    async def keeps_payment_records(self, user_id: str) -> bool:
        """Whether deleting them leaves a record of their payments (D145)."""
        response = await self._http.get(
            f"/v1/deletions/user/{user_id}", headers=self._headers(False)
        )
        response.raise_for_status()
        return bool(response.json()["keeps_payment_records"])

    async def undo_delete(self, user_id: str) -> bool:
        response = await self._http.delete(
            f"/v1/deletions/user/{user_id}", headers=self._headers(False)
        )
        return response.is_success

    async def save_setup(self, user_id: str, choices: Mapping[str, object]) -> None:
        """The first setup's answers (D43), as Ava's SetupBody reads them; an empty dict
        skips it."""
        response = await self._http.put(
            f"/v1/people/{user_id}/setup", json=choices, headers=self._headers(False)
        )
        response.raise_for_status()

    async def set_home_currency(self, user_id: str, currency: str) -> None:
        """Rupiah ("IDR") or yen ("JPY"); only new entries follow it (D39)."""
        response = await self._http.put(
            f"/v1/people/{user_id}/home-currency",
            json={"home_currency": currency},
            headers=self._headers(False),
        )
        response.raise_for_status()

    async def due_summaries(self) -> list[DaySummaryJson]:
        """Every daily summary whose time has come (D42); the bot sends and marks each."""
        response = await self._http.get("/v1/daily-summaries/due", headers=self._headers(False))
        response.raise_for_status()
        return response.json()["summaries"]

    async def summary_sent(self, user_id: str, day: str) -> None:
        response = await self._http.post(
            f"/v1/daily-summaries/{user_id}/sent", json={"day": day}, headers=self._headers(False)
        )
        response.raise_for_status()

    async def set_daily_summary(self, user_id: str, is_enabled: bool) -> SummarySettingsJson:
        """Turns the person's daily summary on or off; the answer has its time too."""
        response = await self._http.put(
            f"/v1/people/{user_id}/daily-summary",
            json={"is_enabled": is_enabled},
            headers=self._headers(False),
        )
        response.raise_for_status()
        return response.json()
