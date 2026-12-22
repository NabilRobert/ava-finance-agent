"""Thumbs up or down on an answer (A7; src/ava/ask/answer_feedback.py, src/ava/api/feedback.py):
only the person's own answered question, in its scope; the newest thumb counts; the Ask
thread shows it again."""

import uuid
from datetime import UTC, datetime

import httpx
from sqlalchemy import select

from ava.ask.chat import Exchange, Thread, keep_exchange
from ava.ask.chat_read import read_thread
from ava.content.chat_tables import ChatChannel, ChatKind
from ava.metadata.tables import feedback
from ava.metadata.vocabulary import RequestStatus
from ava.metadata.writer import record_requests
from tests.conftest import Databases
from tests.support.ava_client import add_person, ava_client, headers
from tests.support.factories import request

MASTER_KEY = b"k" * 32


async def _asked(
    databases: Databases,
    user_id: uuid.UUID,
    status: RequestStatus = RequestStatus.SUCCEEDED,
    business_id: uuid.UUID | None = None,
) -> uuid.UUID:
    """A question this person asked, answered unless another status is given."""
    record = request(datetime.now(UTC), status, user_id, business_id)
    async with databases.owner.begin() as connection:
        await record_requests(connection, [record])
    return record.request_id


async def _rate(
    databases: Databases, user_id: uuid.UUID, request_id: uuid.UUID, rating: str, **scope: str
) -> httpx.Response:
    body = {"user_id": str(user_id), "rating": rating, **scope}
    async with ava_client(databases.app) as client:
        return await client.post(
            f"/v1/questions/{request_id}/feedback", json=body, headers=headers()
        )


async def _kept(databases: Databases, request_id: uuid.UUID) -> str | None:
    async with databases.owner.connect() as connection:
        rating = await connection.scalar(
            select(feedback.c.rating).where(feedback.c.request_id == request_id)
        )
    return str(rating) if rating else None


async def test_a_person_rates_their_answer_and_may_change_their_mind(
    databases: Databases,
) -> None:
    me = await add_person(databases.app)
    asked = await _asked(databases, me)
    assert (await _rate(databases, me, asked, "up")).json() == {"status": "rated", "rating": "up"}
    await _rate(databases, me, asked, "down")
    assert await _kept(databases, asked) == "down"


async def test_someone_elses_answer_looks_like_no_answer_at_all(databases: Databases) -> None:
    me = await add_person(databases.app)
    someone = await add_person(databases.app)
    theirs = await _asked(databases, someone)
    response = await _rate(databases, me, theirs, "down")
    assert response.status_code == 404
    assert await _kept(databases, theirs) is None


async def test_a_refused_or_failed_question_cannot_be_rated(databases: Databases) -> None:
    me = await add_person(databases.app)
    failed = await _asked(databases, me, RequestStatus.FAILED)
    assert (await _rate(databases, me, failed, "up")).status_code == 404


async def test_a_business_answer_is_rated_only_in_that_business(databases: Databases) -> None:
    business_id = uuid.uuid4()
    me = await add_person(databases.app, business_id)
    in_business = await _asked(databases, me, business_id=business_id)
    assert (await _rate(databases, me, in_business, "up")).status_code == 404  # personal scope
    rated = await _rate(databases, me, in_business, "up", business_id=str(business_id))
    assert rated.status_code == 200


async def test_the_ask_thread_shows_the_thumb_again(databases: Databases) -> None:
    me = await add_person(databases.app)
    asked = await _asked(databases, me)
    thread = Thread(me, None)
    exchange = Exchange(ChatKind.QUESTION, ChatChannel.WEB, {"text": "q"}, asked)
    async with databases.app.begin() as connection:
        await keep_exchange(connection, MASTER_KEY, thread, exchange, datetime.now(UTC))
    await _rate(databases, me, asked, "up")
    async with databases.app.begin() as connection:
        shown = await read_thread(connection, MASTER_KEY, thread, None)
    assert shown[0]["rating"] == "up"
