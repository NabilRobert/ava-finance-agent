"""The run history (D101): Proses Yosan's requests a page at a time, at any age, newest
first, each page starting where the one before ended (src/ava/activity/overview.py)."""

import json
import uuid
from datetime import UTC, datetime, timedelta

import httpx

from ava.activity.details import RequestRow
from ava.activity.overview import next_cursor
from ava.metadata.tables import requests
from ava.metadata.vocabulary import RequestKind, RequestStatus

from ...conftest import Databases
from ...support.activity_json import ActivityHistoryJson
from ...support.ava_client import add_person, admin_headers, ava_client, headers
from ...support.scripted_model import scripted_model, services_with

HISTORY = "/v1/admin/activity/history"
NOW = datetime.now(UTC)
MARCH: dict[str, object] = {"date_from": "2026-03-01", "date_to": "2026-03-31"}


async def _ran(databases: Databases, *, days_ago: float, kind: str = "ask") -> uuid.UUID:
    request_id, at = uuid.uuid4(), NOW - timedelta(days=days_ago)
    async with databases.owner.begin() as connection:
        await connection.execute(
            requests.insert().values(
                request_id=request_id, kind=kind, status="succeeded", started_at=at,
                finished_at=at, schema_version=1, updated_at=at,
            )
        )  # fmt: skip
    return request_id


async def _page(client: httpx.AsyncClient, **params: str) -> ActivityHistoryJson:
    response = await client.get(HISTORY, params=params, headers=admin_headers())
    assert response.status_code == 200, response.text
    return response.json()


def _ids(page: ActivityHistoryJson) -> list[str]:
    return [request["request_id"] for request in page["requests"]]


async def test_only_the_admin_reads_the_history(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        response = await client.get(HISTORY, headers=admin_headers(admin_key=None))
    assert response.status_code == 401


async def test_the_history_reaches_past_the_dashboard_s_week(databases: Databases) -> None:
    old = await _ran(databases, days_ago=90)
    async with ava_client(databases.app) as client:
        page = await _page(client)
    assert _ids(page) == [str(old)]
    assert page["next_cursor"] is None


async def test_pages_follow_on_with_no_gap_and_no_repeat(databases: Databases) -> None:
    # Two start at the same moment: their ids keep them in one order across pages.
    ran = [await _ran(databases, days_ago=days) for days in (1, 2, 2, 2, 3)]
    tied = sorted(ran[1:4], key=str, reverse=True)
    seen: list[str] = []
    async with ava_client(databases.app) as client:
        page = await _page(client, limit="2")
        seen += _ids(page)
        while page["next_cursor"] is not None:
            cursor = page["next_cursor"]
            before = {"before_at": cursor["started_at"], "before_id": cursor["request_id"]}
            page = await _page(client, limit="2", **before)
            seen += _ids(page)
    expected = [ran[0], *tied, ran[4]]
    assert seen == [str(request_id) for request_id in expected]  # newest first, each once


async def test_since_and_until_bound_the_span(databases: Databases) -> None:
    await _ran(databases, days_ago=40)
    inside = await _ran(databases, days_ago=20)
    await _ran(databases, days_ago=1)
    span = {
        "since": (NOW - timedelta(days=30)).isoformat(),
        "until": (NOW - timedelta(days=10)).isoformat(),
    }
    async with ava_client(databases.app) as client:
        assert _ids(await _page(client, **span)) == [str(inside)]


async def test_a_cursor_needs_both_its_halves(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        response = await client.get(
            HISTORY, params={"before_at": NOW.isoformat()}, headers=admin_headers()
        )
    assert response.status_code == 422


async def test_the_history_never_shows_what_was_said(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    services = services_with(scripted_model(MARCH, lambda _results: "Toko Kenanga: Rp350.000."))
    async with ava_client(databases.app, services) as client:
        body = {"user_id": str(user_id), "question": "Berapa ke Toko Kenanga bulan Maret?"}
        await client.post("/v1/questions", json=body, headers=headers())
        page = await _page(client)
    assert [request["kind"] for request in page["requests"]] == ["ask"]
    assert "Kenanga" not in json.dumps(page)


def _row(minutes_ago: int) -> RequestRow:
    at = NOW - timedelta(minutes=minutes_ago)
    return RequestRow(
        uuid.uuid4(),
        None,
        None,
        RequestKind.ASK,
        RequestStatus.SUCCEEDED,
        None,
        None,
        None,
        at,
        1.0,
        None,
    )


def test_a_category_page_cut_short_goes_on_after_its_last_row() -> None:
    scanned = [_row(minutes) for minutes in range(6)]
    matching = scanned[:4]  # four matched, a page holds two
    cursor = next_cursor(scanned, 6, matching, 2)
    assert cursor is not None and cursor.request_id == matching[1].request_id


def test_a_full_read_goes_on_after_the_last_row_read() -> None:
    scanned = [_row(minutes) for minutes in range(6)]
    cursor = next_cursor(scanned, 6, scanned[:1], 2)
    assert cursor is not None and cursor.request_id == scanned[-1].request_id


def test_a_short_read_reached_the_oldest_request() -> None:
    scanned = [_row(minutes) for minutes in range(3)]
    assert next_cursor(scanned, 6, scanned, 6) is None
