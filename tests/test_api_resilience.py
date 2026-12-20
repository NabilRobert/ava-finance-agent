"""What keeps Ava honest when callers or the database misbehave: an oversized upload refused
before it's read, a question that doesn't use up an entry slot, a broken stream that says
so, and a request left running closed by the nightly purge."""

import uuid
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import select

import ava.ask.answer
from ava.deletion.retention import STALE_REQUEST_AGE, purge_expired
from ava.entries.files import MAX_FILE_BYTES
from ava.metadata.records import RequestRecord
from ava.metadata.tables import requests
from ava.metadata.vocabulary import RequestKind, RequestStatus
from ava.metadata.writer import record_requests
from ava.rate_limits import PersonLimits
from tests.ava_client import add_person, ava_client, headers
from tests.conftest import Databases
from tests.scripted_model import scripted_model, services_with


async def test_an_upload_that_says_it_is_too_big_is_refused_before_it_is_read(
    databases: Databases,
) -> None:
    multipart = {**headers(), "Content-Type": "multipart/form-data; boundary=x"}
    body = b"x" * (MAX_FILE_BYTES + 200 * 1024)  # never parsed: the length alone refuses it
    async with ava_client(databases.app) as client:
        response = await client.post("/v1/attachments", content=body, headers=multipart)
    assert (response.status_code, response.json()["reason"]) == (413, "file_too_large")


async def test_a_message_that_isnt_an_entry_doesnt_use_up_the_entry_limit(
    databases: Databases,
) -> None:
    me = await add_person(databases.app)
    services = services_with(scripted_model(None, lambda _results: "Halo."))
    strict = replace(services, limits=PersonLimits(entries=1))
    async with ava_client(databases.app, strict) as client:
        questions = [
            await client.post(
                "/v1/entries/drafts",
                json={"user_id": str(me), "text": "berapa pengeluaranku?"},
                headers=headers(),
            )
            for _ in range(3)
        ]
        entry = await client.post(
            "/v1/entries/drafts", json={"user_id": str(me), "text": "kopi 25rb"}, headers=headers()
        )
    assert [response.json()["status"] for response in questions] == ["not_an_entry"] * 3
    assert entry.json()["status"] == "draft"


async def test_a_stream_that_breaks_on_the_database_ends_with_an_error_event(
    databases: Databases, monkeypatch: pytest.MonkeyPatch
) -> None:
    me = await add_person(databases.app)
    services = services_with(scripted_model(None, lambda _results: "You spent nothing."))

    async def broken_conclude(*_args: Any) -> list[dict[str, Any]]:
        raise ConnectionError("the database went away")

    monkeypatch.setattr(ava.ask.answer, "conclude", broken_conclude)
    async with ava_client(databases.app, services) as client:
        answer = await client.post(
            "/v1/questions", json={"user_id": str(me), "question": "berapa?"}, headers=headers()
        )
    assert answer.text.splitlines()[-1].startswith('{"type": "error"')


async def _running_request(
    databases: Databases, user_id: uuid.UUID, started: datetime
) -> uuid.UUID:
    request_id = uuid.uuid4()
    record = RequestRecord(
        request_id=request_id,
        user_id=user_id,
        business_id=None,
        kind=RequestKind.ASK,
        document_type=None,
        status=RequestStatus.RUNNING,
        refusal_reason=None,
        cache_hit=None,
        trace_id=None,
        started_at=started,
        finished_at=None,
        updated_at=started,
    )
    async with databases.owner.begin() as connection:
        await record_requests(connection, [record])
    return request_id


async def test_the_nightly_purge_closes_a_request_left_running(databases: Databases) -> None:
    me = await add_person(databases.app)
    now = datetime.now(UTC)
    abandoned = await _running_request(
        databases, me, now - STALE_REQUEST_AGE - timedelta(minutes=1)
    )
    answering = await _running_request(databases, me, now - timedelta(seconds=10))
    result = await purge_expired(databases.owner, now)
    async with databases.owner.connect() as connection:
        statuses = dict(
            (await connection.execute(select(requests.c.request_id, requests.c.status))).all()
        )
    assert result.stale_requests == 1
    assert (statuses[abandoned], statuses[answering]) == ("failed", "running")
