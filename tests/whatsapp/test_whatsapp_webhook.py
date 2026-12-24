"""The webhook's door (D72): signed or refused, capped, replay-safe, and quiet for groups and
Yosan's own messages. A failure answers 500 so WAHA sends the event again. The service won't
start beside a WAHA that answers without its API key."""

import json
import time

import httpx
import pytest

from whatsapp import conversation
from whatsapp.app import WahaUnlockedError, require_locked_waha
from whatsapp.webhook import MAX_BODY_BYTES, MAX_EVENT_AGE

from ..conftest import Databases
from ..support.whatsapp_fixtures import (
    FakeWaha,
    gateway_for,
    new_lid,
    new_message_id,
    signature_for,
    text_event,
)
from ..support.whatsapp_talk import is_agreement, talk

GROUP = "120363000000000000@g.us"


async def test_an_unsigned_event_is_refused_and_reaches_no_code(databases: Databases) -> None:
    async with talk(databases.app) as chat:
        body = json.dumps(text_event(new_lid(), "halo")).encode()
        response = await chat.service.post("/webhook", content=body)
    assert response.status_code == 401
    assert chat.waha.requests == []


async def test_an_event_signed_with_another_key_is_refused(databases: Databases) -> None:
    async with talk(databases.app) as chat:
        body = json.dumps(text_event(new_lid(), "halo")).encode()
        forged = {
            "X-Webhook-Hmac": signature_for(body, "another-key"),
            "X-Webhook-Hmac-Algorithm": "sha512",
        }
        response = await chat.service.post("/webhook", content=body, headers=forged)
    assert response.status_code == 403
    assert chat.waha.requests == []


async def test_a_body_over_the_cap_is_refused_before_the_signature_is_read(
    databases: Databases,
) -> None:
    async with talk(databases.app) as chat:
        response = await chat.service.post("/webhook", content=b"x" * (MAX_BODY_BYTES + 1))
    assert response.status_code == 413


async def test_a_signed_body_that_is_not_an_event_answers_400(databases: Databases) -> None:
    async with talk(databases.app) as chat:
        body = b"not json"
        headers = {"X-Webhook-Hmac": signature_for(body), "X-Webhook-Hmac-Algorithm": "sha512"}
        response = await chat.service.post("/webhook", content=body, headers=headers)
    assert response.status_code == 400


async def test_an_event_older_than_a_day_is_dropped_unanswered(databases: Databases) -> None:
    old = int(time.time() - MAX_EVENT_AGE.total_seconds() - 60)
    async with talk(databases.app) as chat:
        heard = await chat.send(text_event(new_lid(), "halo", sent_at=old))
    assert heard == []


async def test_an_event_sent_twice_is_answered_once(databases: Databases) -> None:
    event = text_event(new_lid(), "halo", message_id=new_message_id())
    async with talk(databases.app) as chat:
        first = await chat.send(event)
        again = await chat.send(event)
    assert is_agreement(first)
    assert again == []


async def test_a_group_message_gets_no_reply(databases: Databases) -> None:
    async with talk(databases.app) as chat:
        assert await chat.say(GROUP, "halo") == []


async def test_yosans_own_message_gets_no_reply(databases: Databases) -> None:
    async with talk(databases.app) as chat:
        assert await chat.send(text_event(new_lid(), "halo", from_me=True)) == []


async def test_a_failure_answers_500_and_the_retry_is_answered(
    databases: Databases, monkeypatch: pytest.MonkeyPatch
) -> None:
    event, real_handle = text_event(new_lid(), "halo"), conversation.handle

    async def failing(*_: object) -> list[str]:
        raise RuntimeError("Ava is down")

    async with talk(databases.app) as chat:
        monkeypatch.setattr(conversation, "handle", failing)
        failed = await chat.post(event)
        monkeypatch.setattr(conversation, "handle", real_handle)
        retried = await chat.send(event)
    assert failed.status_code == 500
    assert is_agreement(retried)


async def test_a_reply_waha_cannot_send_still_answers_200(databases: Databases) -> None:
    async with talk(databases.app) as chat:
        chat.waha.is_down = True
        response = await chat.post(text_event(new_lid(), "halo"))
    assert response.status_code == 200
    assert chat.waha.texts == []


async def test_health_answers_and_the_api_docs_are_off(databases: Databases) -> None:
    async with talk(databases.app) as chat:
        health = await chat.service.get("/health")
        docs = [(await chat.service.get(path)).status_code for path in ("/docs", "/openapi.json")]
    assert health.status_code == 200
    assert docs == [404, 404]


async def test_the_service_starts_beside_a_waha_that_demands_its_key() -> None:
    await require_locked_waha(gateway_for(FakeWaha()))


async def test_the_service_refuses_to_start_beside_a_waha_without_a_key() -> None:
    with pytest.raises(WahaUnlockedError, match="WAHA_API_KEY_SHA512"):
        await require_locked_waha(gateway_for(FakeWaha(is_unlocked=True)))


async def test_the_service_waits_for_a_waha_that_is_still_starting() -> None:
    waha = FakeWaha(refusals_left=2)
    await require_locked_waha(gateway_for(waha), wait_seconds=5, retry_seconds=0)
    assert len(waha.requests) == 3


async def test_a_waha_that_never_listens_stops_startup_after_the_wait() -> None:
    waha = FakeWaha(refusals_left=1_000)
    with pytest.raises(httpx.ConnectError):
        await require_locked_waha(gateway_for(waha), wait_seconds=0.05, retry_seconds=0.01)


async def test_a_waha_without_a_key_is_refused_even_after_the_wait() -> None:
    waha = FakeWaha(refusals_left=1, is_unlocked=True)
    with pytest.raises(WahaUnlockedError):
        await require_locked_waha(gateway_for(waha), wait_seconds=5, retry_seconds=0)
