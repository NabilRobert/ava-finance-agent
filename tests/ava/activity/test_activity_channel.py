"""Each request's channel on Yosan at work and the Logs page (migration 0068): the client
service names it on every call (src/ava/request/channel.py), the request keeps it, and
the list can be cut to one channel."""

import uuid
from datetime import UTC, datetime, timedelta

import httpx
import pytest

from ava.ask.answer import AskServices
from ava.metadata.tables import request_channels, requests

from ...conftest import Databases
from ...support.activity_json import ActivityHistoryJson
from ...support.ava_client import add_person, admin_headers, ava_client, headers
from ...support.scripted_model import scripted_model, services_with

HISTORY = "/v1/admin/activity/history"
DASHBOARD = "/v1/admin/activity"
CHANNEL_HEADER = "X-Ava-Channel"
NOW = datetime.now(UTC)
MARCH: dict[str, object] = {"date_from": "2026-03-01", "date_to": "2026-03-31"}


async def _asked(client: httpx.AsyncClient, user_id: uuid.UUID, channel: str | None) -> None:
    call_headers = headers()
    if channel is not None:
        call_headers[CHANNEL_HEADER] = channel
    body = {"user_id": str(user_id), "question": "Berapa ke Toko Kenanga bulan Maret?"}
    response = await client.post("/v1/questions", json=body, headers=call_headers)
    assert response.status_code == 200, response.text


async def _channels(client: httpx.AsyncClient, path: str, **params: str) -> list[str | None]:
    response = await client.get(path, params=params, headers=admin_headers())
    assert response.status_code == 200, response.text
    page: ActivityHistoryJson = response.json()
    return [request["channel"] for request in page["requests"]]


async def _ran(databases: Databases, channel: str | None, minutes_ago: int) -> None:
    request_id, at = uuid.uuid4(), NOW - timedelta(minutes=minutes_ago)
    async with databases.owner.begin() as connection:
        await connection.execute(
            requests.insert().values(
                request_id=request_id, kind="ask", status="succeeded", started_at=at,
                finished_at=at, schema_version=1, updated_at=at,
            )
        )  # fmt: skip
        if channel is not None:
            row = {"request_id": request_id, "channel": channel}
            await connection.execute(request_channels.insert().values(row))


def _answering() -> AskServices:
    return services_with(scripted_model(MARCH, lambda _results: "Toko Kenanga: Rp350.000."))


async def test_a_request_keeps_the_channel_its_call_named(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app, _answering()) as client:
        await _asked(client, user_id, "whatsapp")
        assert await _channels(client, HISTORY) == ["whatsapp"]


async def test_a_request_from_a_call_naming_no_channel_has_none(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app, _answering()) as client:
        await _asked(client, user_id, None)
        assert await _channels(client, HISTORY) == [None]


async def test_a_channel_named_on_one_call_never_labels_the_next(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app, _answering()) as client:
        await _asked(client, user_id, "telegram")
        await _asked(client, user_id, None)
        assert await _channels(client, HISTORY) == [None, "telegram"]  # newest first


async def test_a_channel_header_naming_no_channel_is_refused(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    body = {"user_id": str(user_id), "question": "Berapa?"}
    async with ava_client(databases.app) as client:
        response = await client.post(
            "/v1/questions", json=body, headers={**headers(), CHANNEL_HEADER: "pigeon"}
        )
    assert response.status_code == 400
    assert "telegram, web, whatsapp" in response.text
    assert "pigeon" not in response.text  # what was sent is never echoed


async def test_the_health_check_ignores_a_channel_header(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        response = await client.get("/health", headers={CHANNEL_HEADER: "pigeon"})
    assert response.status_code == 200


@pytest.mark.parametrize("path", [DASHBOARD, HISTORY])
async def test_the_list_cut_to_a_channel_shows_only_that_channel(
    databases: Databases, path: str
) -> None:
    await _ran(databases, "telegram", minutes_ago=3)
    await _ran(databases, "whatsapp", minutes_ago=2)
    await _ran(databases, None, minutes_ago=1)
    async with ava_client(databases.app) as client:
        assert await _channels(client, path, channel="whatsapp") == ["whatsapp"]
        assert await _channels(client, path) == [None, "whatsapp", "telegram"]
