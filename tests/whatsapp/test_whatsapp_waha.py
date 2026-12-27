"""The WAHA adapter on its own: what it trusts, and exactly what it sends (D72).

Copied from the finance tracker (financed-the-tracker, tests/test_waha.py at f9482b5), with
Yosan's changes: a photo's caption is its text, media is fetched on request within the
size limit, and the session's status is read for the heartbeat.
"""

import json
from datetime import UTC, datetime

import httpx
import pytest

from whatsapp.gateway import (
    ChannelStopped,
    IncomingMessage,
    MalformedEventError,
    MediaUnavailableError,
    Sender,
)
from whatsapp.waha import WahaGateway

from ..support.whatsapp_fixtures import (
    API_KEY,
    MAX_MEDIA_BYTES,
    PHOTO_BYTES,
    SESSION,
    WAHA_URL,
    WEBHOOK_KEY,
    FakeWaha,
    WahaEvent,
    gateway_for,
    photo_event,
    status_event,
    text_event,
)

LID = "12345@lid"
# A contact card as WhatsApp sends it: someone else's name and number (invented).
CONTACT_CARD = "BEGIN:VCARD\nVERSION:3.0\nFN:Budi Contoh\nTEL;type=CELL:0812345678\nEND:VCARD"
PHONE = "628120000021"
PHONE_CHAT = f"{PHONE}@c.us"


def read(event: WahaEvent) -> IncomingMessage | ChannelStopped | None:
    return gateway_for(FakeWaha()).read_event(event)


def test_a_text_message_is_read_exactly() -> None:
    event = text_event(LID, "makan 25rb", message_id="m1", sent_at=1_800_000_000)
    sent_at = datetime.fromtimestamp(1_800_000_000, tz=UTC)
    assert read(event) == IncomingMessage("m1", LID, "makan 25rb", sent_at)


@pytest.mark.parametrize("chat_id", [LID, PHONE_CHAT])
def test_direct_chats_are_read(chat_id: str) -> None:
    assert read(text_event(chat_id, "halo")) is not None


@pytest.mark.parametrize(
    "chat_id",
    [
        "120363000000000000@g.us",
        "status@broadcast",
        "status@c.us",
        "120363000000000000@newsletter",
        "x",
        "",
    ],
)
def test_only_direct_chats_reach_yosan(chat_id: str) -> None:
    assert read(text_event(chat_id, "makan 25rb")) is None


def test_yosans_own_messages_are_ignored() -> None:
    assert read(text_event(LID, "makan 25rb", from_me=True)) is None


@pytest.mark.parametrize("body", ["", "   "])
def test_an_empty_body_counts_as_no_text(body: str) -> None:
    message = read(text_event(LID, body))
    assert isinstance(message, IncomingMessage)
    assert message.text is None


def test_a_photos_caption_is_its_text() -> None:
    message = read(photo_event(LID, "kopi 35rb"))
    assert isinstance(message, IncomingMessage)
    assert (message.text, message.has_media) == ("kopi 35rb", True)


@pytest.mark.parametrize("mimetype", ["audio/ogg; codecs=opus", "application/pdf"])
def test_media_that_says_it_is_not_a_photo_is_ignored(mimetype: str) -> None:
    assert read(photo_event(LID, "kopi 35rb", mimetype=mimetype)) is None


@pytest.mark.parametrize("mimetype", ["image/jpeg", None])
def test_a_photo_or_media_of_no_known_type_is_read_as_a_photo(mimetype: str | None) -> None:
    message = read(photo_event(LID, "kopi 35rb", mimetype=mimetype))
    assert isinstance(message, IncomingMessage)
    assert message.has_media


def test_a_sticker_is_ignored() -> None:
    assert read(photo_event(LID, "", mimetype="image/webp")) is None


def test_a_contact_card_is_ignored() -> None:
    event = text_event(LID, "")
    event["payload"]["vCards"] = [CONTACT_CARD]
    assert read(event) is None


def test_a_contact_cards_text_in_the_body_is_ignored() -> None:
    assert read(text_event(LID, CONTACT_CARD)) is None


def test_a_shared_location_is_ignored() -> None:
    event = text_event(LID, "Warung Kopi, Jl. Contoh 1")
    event["payload"]["location"] = {"latitude": -6.2, "longitude": 106.8}
    assert read(event) is None


def test_a_text_with_waha_s_empty_card_list_is_still_read() -> None:
    event = text_event(LID, "makan 25rb")
    event["payload"]["vCards"] = []
    message = read(event)
    assert isinstance(message, IncomingMessage)
    assert message.text == "makan 25rb"


@pytest.mark.parametrize(
    ("reply_to", "is_quoting"),
    [({"id": "false_answer", "body": "Pengeluaranmu Rp0."}, True), (None, False), ({}, False)],
)
def test_a_reply_that_quotes_a_message_is_marked_so(
    reply_to: dict[str, str] | None, is_quoting: bool
) -> None:
    event = text_event(LID, "👍")
    event["payload"]["replyTo"] = reply_to
    message = read(event)
    assert isinstance(message, IncomingMessage)
    assert message.is_quoting is is_quoting


def test_a_missing_from_me_is_malformed_rather_than_assumed() -> None:
    event = text_event(LID, "halo")
    del event["payload"]["fromMe"]
    with pytest.raises(MalformedEventError):
        read(event)


def test_an_event_for_another_session_is_ignored() -> None:
    event = text_event(LID, "halo")
    event["session"] = "someone-else"
    assert read(event) is None


# SCAN_QR_CODE is Yosan's addition: a session with its files restarts as STARTING, then
# WORKING, so one asking for a QR code has come unlinked.
@pytest.mark.parametrize("status", ["STOPPED", "FAILED", "SCAN_QR_CODE"])
def test_a_stopped_session_is_reported(status: str) -> None:
    assert read(status_event(status)) == ChannelStopped(status)


@pytest.mark.parametrize("status", ["WORKING", "STARTING"])
def test_a_healthy_status_is_not_reported(status: str) -> None:
    assert read(status_event(status)) is None


async def test_a_lid_sender_keeps_the_lid_and_learns_the_phone() -> None:
    waha = FakeWaha()
    waha.pair(LID, PHONE)
    assert await gateway_for(waha).identify(LID) == Sender(LID, PHONE, LID)


async def test_a_lid_with_no_known_phone_has_none() -> None:
    assert await gateway_for(FakeWaha()).identify(LID) == Sender(LID, None, LID)


async def test_a_phone_sender_becomes_its_lid_and_replies_to_where_it_came_from() -> None:
    waha = FakeWaha()
    waha.pair(LID, PHONE)
    assert await gateway_for(waha).identify(PHONE_CHAT) == Sender(LID, PHONE, PHONE_CHAT)


async def test_a_phone_sender_with_no_lid_stays_on_its_chat_id() -> None:
    expected = Sender(PHONE_CHAT, PHONE, PHONE_CHAT)
    assert await gateway_for(FakeWaha()).identify(PHONE_CHAT) == expected


@pytest.mark.parametrize(
    "pairing", [{"lid": LID, "pn": None}, {"lid": LID}, {"lid": LID, "pn": "garbage"}]
)
async def test_a_lookup_with_no_usable_phone_gives_none(pairing: dict[str, str | None]) -> None:
    transport = httpx.MockTransport(lambda _: httpx.Response(200, json=pairing))
    client = httpx.AsyncClient(transport=transport)
    gateway = WahaGateway(client, WAHA_URL, API_KEY, SESSION, WEBHOOK_KEY, MAX_MEDIA_BYTES)
    assert (await gateway.identify(LID)).phone is None


async def test_a_lookup_outage_raises_rather_than_treating_the_sender_as_a_stranger() -> None:
    waha = FakeWaha(is_lookup_down=True)
    with pytest.raises(httpx.HTTPStatusError):
        await gateway_for(waha).identify(LID)


async def test_a_lookup_escapes_the_id_so_it_cannot_change_the_path() -> None:
    waha = FakeWaha()
    await gateway_for(waha).identify("../sendText@lid")
    assert b"/lids/..%2FsendText%40lid" in waha.requests[0].url.raw_path


async def test_sending_marks_the_chat_seen_then_replies_with_previews_off() -> None:
    waha = FakeWaha()
    await gateway_for(waha).send_text(LID, "halo")
    paths = [request.url.path for request in waha.requests]
    assert paths == ["/api/sendSeen", "/api/sendText"]
    assert json.loads(waha.requests[0].content) == {"session": SESSION, "chatId": LID}
    assert json.loads(waha.requests[1].content) == {
        "session": SESSION,
        "chatId": LID,
        "text": "halo",
        "linkPreview": False,
    }


async def test_a_send_that_fails_once_is_tried_again() -> None:
    waha = FakeWaha(failures_left=1)
    await gateway_for(waha).send_text(LID, "halo")
    assert waha.texts == ["halo"]


async def test_a_failed_send_raises() -> None:
    with pytest.raises(httpx.HTTPStatusError):
        await gateway_for(FakeWaha(is_down=True)).send_text(LID, "halo")


async def test_the_api_key_travels_in_a_header_only() -> None:
    waha = FakeWaha()
    gateway = gateway_for(waha)
    await gateway.identify(LID)
    await gateway.send_text(LID, "halo")
    await gateway.download_media(LID, "m1")
    for request in waha.requests:
        assert request.headers["X-Api-Key"] == API_KEY
        assert API_KEY not in str(request.url)


async def test_a_photo_is_fetched_on_request_with_its_type() -> None:
    media = await gateway_for(FakeWaha()).download_media(LID, "m1")
    assert (media.content, media.content_type) == (PHOTO_BYTES, "image/jpeg")


async def test_a_photo_is_asked_for_by_its_escaped_chat_and_message() -> None:
    waha = FakeWaha()
    await gateway_for(waha).download_media(LID, "a/b")
    first = waha.requests[0]
    assert first.url.raw_path.startswith(b"/api/default/chats/12345%40lid/messages/a%2Fb")
    assert first.url.params["downloadMedia"] == "true"


async def test_a_file_address_on_another_host_still_goes_to_waha_only() -> None:
    waha = FakeWaha(file_url="https://attacker.example/api/files/default/photo.jpeg")
    await gateway_for(waha).download_media(LID, "m1")
    assert {request.url.host for request in waha.requests} == {"127.0.0.1"}


@pytest.mark.parametrize("file_url", ["", "https://attacker.example/steal", "/api/sendText"])
async def test_a_file_address_outside_waha_s_files_is_refused(file_url: str) -> None:
    with pytest.raises(MediaUnavailableError):
        await gateway_for(FakeWaha(file_url=file_url)).download_media(LID, "m1")


async def test_a_photo_past_the_size_limit_is_refused() -> None:
    waha = FakeWaha(photo=b"x" * (MAX_MEDIA_BYTES + 1))
    with pytest.raises(MediaUnavailableError):
        await gateway_for(waha).download_media(LID, "m1")


async def test_a_photo_exactly_at_the_size_limit_is_fetched() -> None:
    waha = FakeWaha(photo=b"x" * MAX_MEDIA_BYTES)
    media = await gateway_for(waha).download_media(LID, "m1")
    assert len(media.content) == MAX_MEDIA_BYTES


async def test_the_session_status_is_read_for_the_heartbeat() -> None:
    assert await gateway_for(FakeWaha(status="FAILED")).session_status() == "FAILED"
