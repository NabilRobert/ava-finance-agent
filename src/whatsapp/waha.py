"""WAHA: the only file that knows its API (D72).

The shapes here come from WAHA's docs, not from a live session: the checks in docs/deploy.md
confirm them once the number is linked. Anything unexpected in a signed event fails rather
than being guessed at, because a wrong sender writes to the wrong person's records.

Only direct chats reach Yosan: `@c.us` and `@lid`. Its own messages, groups, broadcasts and
channels are dropped here, so it can't loop or reply where others can read. So are messages
that are neither text nor a photo (a sticker, a voice note, a contact card, a place), as the
bot reads only text and photos: a contact card would put someone else's name and number in
the person's Ask thread.

Copied from the finance tracker (financed-the-tracker, tracker/channel/waha.py at f9482b5).
Changed for Yosan: a photo's caption is its text, and media is fetched only on request
(`download_media`), for a connected person saving a draft, never by WAHA for every message.
The returned file address is trusted for its path alone, so the API key only ever goes to
WAHA's own address. `session_status` serves the heartbeat (W2).
"""

import hashlib
import hmac
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final
from urllib.parse import quote, urlsplit

import httpx
from tenacity import AsyncRetrying, retry_if_exception, stop_after_attempt, wait_exponential

from ava.whatsapp.waha_lids import lid_from_answer
from ava_client import JsonObject, json_object
from whatsapp.gateway import (
    ChannelStopped,
    IncomingMessage,
    MalformedEventError,
    Media,
    MediaUnavailableError,
    Sender,
    SignatureCheck,
)
from whatsapp.waha_json import fields_or_empty, timestamp_of

HMAC_HEADER: Final = "x-webhook-hmac"
ALGORITHM_HEADER: Final = "x-webhook-hmac-algorithm"
ALGORITHM: Final = "sha512"
API_KEY_HEADER: Final = "X-Api-Key"  # Never the query string: URLs end up in logs.
LID_SUFFIX: Final = "@lid"
PHONE_SUFFIX: Final = "@c.us"
MESSAGE_EVENT: Final = "message"
STATUS_EVENT: Final = "session.status"
# SCAN_QR_CODE too: a session waiting for its QR code isn't linked, whatever unlinked it
# (Yosan's addition; the tracker watched only STOPPED and FAILED).
STOPPED_STATUSES: Final = frozenset({"STOPPED", "FAILED", "SCAN_QR_CODE"})
FILES_PATH: Final = "/api/files/"  # where WAHA serves a downloaded file
HTTP_UNAUTHORIZED: Final = 401
HTTP_NOT_FOUND: Final = 404
HTTP_SERVER_ERROR: Final = 500
SEND_ATTEMPTS: Final = 3  # The webhook waits on these, so they stay few.
STICKER_MIMETYPE: Final = "image/webp"  # WhatsApp sends photos as JPEG; stickers are WebP
CONTACT_CARD_START: Final = "BEGIN:VCARD"  # a card's text, if an engine puts it in `body`


@dataclass(frozen=True)
class WahaGateway:
    client: httpx.AsyncClient
    base_url: str
    api_key: str
    session: str
    webhook_key: str
    max_media_bytes: int
    retry_wait_ms: int = 200

    def check_signature(self, body: bytes, headers: Mapping[str, str]) -> SignatureCheck:
        signature = headers.get(HMAC_HEADER)
        if not signature:
            return SignatureCheck.MISSING
        if headers.get(ALGORITHM_HEADER) != ALGORITHM:
            return SignatureCheck.INVALID
        expected = hmac.new(self.webhook_key.encode(), body, hashlib.sha512).hexdigest()
        # Bytes, because compare_digest raises on non-ASCII text.
        is_valid = hmac.compare_digest(expected.encode(), signature.encode())
        return SignatureCheck.VALID if is_valid else SignatureCheck.INVALID

    def read_event(self, event: object) -> IncomingMessage | ChannelStopped | None:
        try:
            fields = json_object(event)
            if fields["session"] != self.session:
                return None
            if fields["event"] == STATUS_EVENT:
                return _read_status(json_object(fields["payload"]))
            if fields["event"] != MESSAGE_EVENT:
                return None
            return _read_message(json_object(fields["payload"]))
        except (KeyError, TypeError, ValueError, OverflowError) as error:
            raise MalformedEventError(type(error).__name__) from None

    async def identify(self, chat_id: str) -> Sender:
        """The stable id for a chat: its LID when WAHA has one, since `@c.us` is the number."""
        if chat_id.endswith(LID_SUFFIX):
            pairing = await self._read_pairing(f"lids/{quote(chat_id, safe='')}")
            return Sender(chat_id, _phone_digits(pairing.get("pn")), chat_id)
        phone = chat_id.removesuffix(PHONE_SUFFIX)
        pairing = await self._read_pairing(f"lids/pn/{quote(phone, safe='')}")
        lid = pairing.get("lid")
        return Sender(lid if isinstance(lid, str) and lid else chat_id, phone, chat_id)

    async def lid_for_phone(self, phone: str) -> str | None:
        """The LID WAHA pairs with the number now, or None when it knows none, read as `ava
        whatsapp-rekey-numbers` reads it (ava/whatsapp/waha_lids.py). Raises httpx.HTTPError
        when WAHA can't be asked, UnreadableLookupError for any other answer."""
        response = await self.client.get(
            f"{self.base_url}/api/{self.session}/lids/pn/{quote(phone, safe='')}",
            headers=self._key(),
        )
        return lid_from_answer(response.status_code, response.content)

    async def send_text(self, to: str, text: str) -> None:
        """Marks the chat seen, as WAHA advises, then replies. Link previews stay off."""
        chat = {"session": self.session, "chatId": to}
        await self._post("sendSeen", chat)
        await self._post("sendText", {**chat, "text": text, "linkPreview": False})

    async def start_typing(self, chat_id: str) -> None:
        """WAHA's shortcut for the chat's "typing" presence. Tried once, unlike a reply: it's
        decoration, and a retry would only make the answer wait (whatsapp/typing_sign.py)."""
        await self._post_once("startTyping", chat_id)

    async def stop_typing(self, chat_id: str) -> None:
        """The chat's presence set back to "paused", which ends the sign."""
        await self._post_once("stopTyping", chat_id)

    async def download_media(self, chat_id: str, message_id: str) -> Media:
        """One message's photo, asked of WAHA now. Raises MediaUnavailableError when WAHA
        has none, or it's past the size limit."""
        chat, message = quote(chat_id, safe=""), quote(message_id, safe="")
        path = f"/api/{self.session}/chats/{chat}/messages/{message}"
        response = await self.client.get(
            f"{self.base_url}{path}", params={"downloadMedia": "true"}, headers=self._key()
        )
        response.raise_for_status()
        media = fields_or_empty(json_object(response.json()).get("media"))
        file_path = urlsplit(str(media.get("url") or "")).path
        if not file_path.startswith(FILES_PATH):
            raise MediaUnavailableError("no file")
        content = await self._read_capped(f"{self.base_url}{file_path}")
        return Media(content, str(media.get("mimetype") or "application/octet-stream"))

    async def session_status(self) -> str:
        """WORKING while the number is linked; FAILED, STOPPED or SCAN_QR_CODE after a ban or a
        logout."""
        response = await self.client.get(
            f"{self.base_url}/api/sessions/{quote(self.session, safe='')}", headers=self._key()
        )
        response.raise_for_status()
        return str(json_object(response.json())["status"])

    async def demands_api_key(self) -> bool:
        """True when WAHA refuses a call made without the key, as it must."""
        response = await self.client.get(f"{self.base_url}/api/sessions")
        return response.status_code == HTTP_UNAUTHORIZED

    def _key(self) -> dict[str, str]:
        return {API_KEY_HEADER: self.api_key}

    async def _read_capped(self, url: str) -> bytes:
        """The file, refused past the limit without trusting Content-Length."""
        content = bytearray()
        async with self.client.stream("GET", url, headers=self._key()) as response:
            response.raise_for_status()
            async for chunk in response.aiter_bytes():
                content.extend(chunk)
                if len(content) > self.max_media_bytes:
                    raise MediaUnavailableError("too large")
        return bytes(content)

    async def _read_pairing(self, path: str) -> JsonObject:
        """A LID and phone pairing, empty if WAHA doesn't know one. An outage raises, so the
        message isn't lost: the webhook answers 500 and WAHA retries."""
        response = await self.client.get(
            f"{self.base_url}/api/{self.session}/{path}", headers=self._key()
        )
        if response.status_code == HTTP_NOT_FOUND:
            return {}
        response.raise_for_status()
        return json_object(response.json())

    async def _post_once(self, path: str, chat_id: str) -> None:
        body = {"session": self.session, "chatId": chat_id}
        response = await self.client.post(
            f"{self.base_url}/api/{path}", json=body, headers=self._key()
        )
        response.raise_for_status()

    async def _post(self, path: str, body: Mapping[str, str | bool]) -> None:
        """Retries only what can't have reached WhatsApp twice: no connection, or WAHA failing."""
        retrying = AsyncRetrying(
            stop=stop_after_attempt(SEND_ATTEMPTS),
            wait=wait_exponential(multiplier=self.retry_wait_ms / 1000),
            retry=retry_if_exception(_is_worth_retrying),
            reraise=True,
        )
        async for attempt in retrying:
            with attempt:
                response = await self.client.post(
                    f"{self.base_url}/api/{path}", json=body, headers=self._key()
                )
                response.raise_for_status()


def _is_worth_retrying(error: BaseException) -> bool:
    if isinstance(error, httpx.HTTPStatusError):
        return error.response.status_code >= HTTP_SERVER_ERROR
    return isinstance(error, httpx.ConnectError | httpx.ConnectTimeout)


def _phone_digits(chat_id: object) -> str | None:
    if not isinstance(chat_id, str) or not chat_id.endswith(PHONE_SUFFIX):
        return None
    return chat_id.removesuffix(PHONE_SUFFIX)


def _read_status(payload: JsonObject) -> ChannelStopped | None:
    status = payload["status"]
    return ChannelStopped(str(status)) if status in STOPPED_STATUSES else None


def _is_direct_chat(chat_id: str) -> bool:
    is_direct = chat_id.endswith((PHONE_SUFFIX, LID_SUFFIX))
    return is_direct and not chat_id.startswith("status@")


def _is_photo_or_unknown(payload: JsonObject) -> bool:
    """With downloads off WAHA may still say the media's type: a voice note or a sticker is
    then ignored. With no type given, the media is treated as a photo."""
    mimetype = fields_or_empty(payload.get("media")).get("mimetype")
    if not isinstance(mimetype, str):
        return True
    return mimetype.startswith("image/") and not mimetype.startswith(STICKER_MIMETYPE)


def _is_card_or_place(payload: JsonObject, body: object) -> bool:
    """A contact card (WAHA's `vCards`, or a card's text in the body) or a shared location."""
    cards = payload.get("vCards")
    has_cards = isinstance(cards, list) and cards != []
    is_card_text = isinstance(body, str) and body.lstrip().upper().startswith(CONTACT_CARD_START)
    return has_cards or is_card_text or bool(payload.get("location"))


def _read_message(payload: JsonObject) -> IncomingMessage | None:
    chat_id, message_id = payload["from"], payload["id"]
    if not isinstance(chat_id, str) or not isinstance(message_id, str) or not message_id:
        raise MalformedEventError("BadIds")
    if payload["fromMe"] or not _is_direct_chat(chat_id):
        return None
    has_media = bool(payload.get("hasMedia", False))
    if has_media and not _is_photo_or_unknown(payload):
        return None
    body = payload.get("body")
    if _is_card_or_place(payload, body):
        return None
    text = body if isinstance(body, str) and body.strip() else None
    sent_at = timestamp_of(payload["timestamp"])
    is_quoting = fields_or_empty(payload.get("replyTo")) != {}  # null or absent: not a reply
    return IncomingMessage(message_id, chat_id, text, sent_at, has_media, is_quoting)
