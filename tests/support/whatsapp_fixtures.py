"""Invented, signed WAHA events, and a stand-in for WAHA's API. No real data, no network.

Copied from the finance tracker (financed-the-tracker, tests/webhook_fixtures.py at f9482b5)
and changed for Yosan: photos are fetched on request, the session's status can be read, and
Yosan's setting names. The shapes come from WAHA's docs, not from a live session; the
checks in docs/deploy.md confirm them once the number is linked.
"""

import asyncio
import hashlib
import hmac
import json
import time
import uuid
from dataclasses import dataclass, field
from typing import Final, Literal, TypedDict

import httpx

from whatsapp.settings import CheckedSettings, WhatsAppSettings
from whatsapp.waha import WahaGateway

WEBHOOK_KEY: Final = "test-webhook-key-not-a-real-one-0"
API_KEY: Final = "test-api-key-not-a-real-one-00000"
SESSION: Final = "default"
WAHA_URL: Final = "http://127.0.0.1:3000"
WEB_URL: Final = "https://yosan.example"
MAX_MEDIA_BYTES: Final = 1024
PHOTO_BYTES: Final = b"\xff\xd8\xff" + b"p" * 64  # starts like a JPEG; Ava checks the rest
FILE_URL: Final = f"http://localhost:3000/api/files/{SESSION}/photo.jpeg"
TYPING_PATHS: Final = ("/api/startTyping", "/api/stopTyping")
HANG_SECONDS: Final = 60.0  # far past typing_sign.TYPING_CALL_SECONDS
# How the fake fails the typing calls only: a 500, a refused connection, or no answer.
type TypingFault = Literal["error", "refused", "hang"]


def settings_environment(caller_key: str = "test-caller-key") -> dict[str, str]:
    return {
        "WAHA_URL": WAHA_URL,
        "WAHA_SESSION": SESSION,
        "WAHA_API_KEY": API_KEY,
        "WAHA_WEBHOOK_HMAC_KEY": WEBHOOK_KEY,
        "AVA_CALLER_KEY": caller_key,
        "AVA_WEB_URL": WEB_URL,
    }


def checked_settings(caller_key: str = "test-caller-key") -> CheckedSettings:
    return WhatsAppSettings.model_validate(settings_environment(caller_key)).checked()


def signature_for(body: bytes, secret: str = WEBHOOK_KEY) -> str:
    return hmac.new(secret.encode(), body, hashlib.sha512).hexdigest()


def signed_headers(body: bytes) -> dict[str, str]:
    return {"X-Webhook-Hmac": signature_for(body), "X-Webhook-Hmac-Algorithm": "sha512"}


def new_lid() -> str:
    return f"{uuid.uuid4().hex}@lid"


def new_message_id() -> str:
    return f"false_{uuid.uuid4().hex}"


class WahaEvent(TypedDict):
    """A WAHA webhook event as these tests build it: the envelope and its payload."""

    id: str
    timestamp: int
    event: str  # "message" or "session.status"
    session: str
    engine: str
    payload: dict[str, object]


def _event(name: str, payload: dict[str, object]) -> WahaEvent:
    return {
        "id": "evt_test",
        "timestamp": 1,
        "event": name,
        "session": SESSION,
        "engine": "GOWS",
        "payload": payload,
    }


def text_event(
    sender: str,
    text: str,
    *,
    message_id: str | None = None,
    from_me: bool = False,
    sent_at: int | None = None,
) -> WahaEvent:
    return _event("message", _message_payload(sender, text, message_id, from_me, sent_at))


def _message_payload(
    sender: str, text: str, message_id: str | None, from_me: bool, sent_at: int | None
) -> dict[str, object]:
    return {
        "id": message_id or new_message_id(),
        "timestamp": sent_at if sent_at is not None else int(time.time()),
        "from": sender,
        "fromMe": from_me,
        "body": text,
        "hasMedia": False,
        "source": "app",
    }


def photo_event(sender: str, caption: str = "", mimetype: str | None = None) -> WahaEvent:
    payload = _message_payload(sender, caption, None, False, None) | {"hasMedia": True}
    if mimetype is not None:
        payload["media"] = {"mimetype": mimetype, "url": None}
    return _event("message", payload)


def status_event(status: str) -> WahaEvent:
    return _event("session.status", {"name": SESSION, "status": status})


@dataclass
class FakeWaha:
    """Stands in for WAHA's API, and keeps what Yosan sent."""

    pairs: list[tuple[str, str]] = field(
        default_factory=list[tuple[str, str]]
    )  # (lid, phone digits)
    texts: list[str] = field(default_factory=list[str])
    sent_to: list[str] = field(default_factory=list[str])
    requests: list[httpx.Request] = field(default_factory=list[httpx.Request])
    photo: bytes = PHOTO_BYTES
    file_url: str = FILE_URL
    status: str = "WORKING"
    failures_left: int = 0
    is_down: bool = False
    is_lookup_down: bool = False
    is_unlocked: bool = False  # started without WAHA_API_KEY: answers anyone
    refusals_left: int = 0  # connections refused first, as while WAHA is still starting
    # A number or LID to the raw answer its lookup gets instead (a null body, a bad LID).
    odd_answers: dict[str, httpx.Response] = field(default_factory=dict[str, httpx.Response])
    lookups: int = 0  # LID lookups asked, in either direction
    typing_fault: TypingFault | None = None  # None: typing calls work

    def pair(self, lid: str, phone: str) -> None:
        self.pairs.append((lid, phone))

    def _lookup(self, path: str) -> httpx.Response:
        self.lookups += 1
        if self.is_lookup_down:
            return httpx.Response(500)
        key = httpx.URL(path).path.rsplit("/", 1)[-1]
        if key in self.odd_answers:
            return self.odd_answers[key]
        for lid, phone in self.pairs:
            if key in (lid, phone):
                return httpx.Response(200, json={"lid": lid, "pn": f"{phone}@c.us"})
        return httpx.Response(404)

    def _media(self, path: str) -> httpx.Response:
        if "/api/files/" in path:
            return httpx.Response(200, content=self.photo)
        return httpx.Response(200, json={"media": {"url": self.file_url, "mimetype": "image/jpeg"}})

    def _sent(self, path: str, request: httpx.Request) -> httpx.Response:
        if self.is_down:
            return httpx.Response(500, json={"error": "down"})
        if self.failures_left > 0:
            self.failures_left -= 1
            return httpx.Response(503)
        if path.endswith("/sendText"):
            body = json.loads(request.content)
            self.texts.append(body["text"])
            self.sent_to.append(body["chatId"])
        return httpx.Response(200, json={})

    def typing_calls(self) -> list[str]:
        """The typing calls and replies in the order they came: "start", "stop", "text"."""
        names = {"/api/startTyping": "start", "/api/stopTyping": "stop", "/api/sendText": "text"}
        paths = [request.url.path for request in self.requests]
        return [names[path] for path in paths if path in names]

    def _typing(self, request: httpx.Request) -> httpx.Response:
        if self.typing_fault == "refused":
            raise httpx.ConnectError("All connection attempts failed", request=request)
        return httpx.Response(500 if self.typing_fault == "error" else 200, json={})

    async def handle_async(self, request: httpx.Request) -> httpx.Response:
        if self.typing_fault == "hang" and request.url.path in TYPING_PATHS:
            self.requests.append(request)
            await asyncio.sleep(HANG_SECONDS)
        return self.handle(request)

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.refusals_left > 0:
            self.refusals_left -= 1
            raise httpx.ConnectError("All connection attempts failed", request=request)
        if request.headers.get("X-Api-Key") != API_KEY and not self.is_unlocked:
            return httpx.Response(401)
        path = request.url.raw_path.decode()
        if "/lids/" in path:
            return self._lookup(httpx.URL(path.replace("%40", "@")).path)
        if "/messages/" in path or "/api/files/" in path:
            return self._media(path)
        if path.startswith("/api/sessions/"):
            return httpx.Response(200, json={"name": SESSION, "status": self.status})
        if path in TYPING_PATHS:  # apart from replies, so a reply's failures stay its own
            return self._typing(request)
        return self._sent(path, request)

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handle_async)


def gateway_for(waha: FakeWaha) -> WahaGateway:
    client = httpx.AsyncClient(transport=waha.transport())
    return WahaGateway(
        client, WAHA_URL, API_KEY, SESSION, WEBHOOK_KEY, MAX_MEDIA_BYTES, retry_wait_ms=0
    )
