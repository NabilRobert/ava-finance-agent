"""A thumb on an answer shown with the ⚠️ warning (bug 150; src/ava/ask/answer_feedback.py).

Ava records such an answer as failed, so it stays out of the cache and counts as a failure,
yet the person read it and may rate it. Only that failure is rateable: its grounding check
failed as ungrounded. A refusal, a provider failure or a broken stream never showed an
answer, and someone else's answer is never theirs to rate.
"""

import json
import uuid
from datetime import UTC, datetime

import httpx
import pytest
from sqlalchemy import select

from ava.ask.answer import AskServices
from ava.metadata.records import RequestRecord, StepRecord
from ava.metadata.tables import feedback, requests
from ava.metadata.vocabulary import (
    ErrorType,
    RefusalReason,
    RequestStatus,
    StepKind,
    StepStatus,
)
from ava.metadata.writer import record_requests, record_steps

from ...conftest import Databases
from ...support.ava_client import add_person, ava_client, headers
from ...support.factories import request
from ...support.scripted_model import failing_model, scripted_model, services_with

QUESTION = "What did I pay for internet in March?"


async def _ask(
    databases: Databases, user_id: uuid.UUID, services: AskServices
) -> list[dict[str, object]]:
    async with ava_client(databases.app, services) as client:
        question = {"user_id": str(user_id), "question": QUESTION}
        response = await client.post("/v1/questions", json=question, headers=headers())
    return [json.loads(line) for line in response.text.splitlines()]


async def _warned_answer(databases: Databases, user_id: uuid.UUID) -> uuid.UUID:
    """The request id of an answer citing an entry it never read, so Ava warned about it."""
    invented = scripted_model(None, lambda _results: f"You paid 1 IDR [entry:{uuid.uuid4()}]")
    done = (await _ask(databases, user_id, services_with(invented)))[-1]
    assert done["is_grounded"] is False
    return uuid.UUID(str(done["request_id"]))


async def _rate(databases: Databases, user_id: uuid.UUID, request_id: uuid.UUID) -> int:
    body = {"user_id": str(user_id), "rating": "down"}
    async with ava_client(databases.app) as client:
        path = f"/v1/questions/{request_id}/feedback"
        response: httpx.Response = await client.post(path, json=body, headers=headers())
    return response.status_code


async def _status_and_rating(
    databases: Databases, request_id: uuid.UUID
) -> tuple[str | None, str | None]:
    async with databases.owner.connect() as connection:
        status = await connection.scalar(
            select(requests.c.status).where(requests.c.request_id == request_id)
        )
        rating = await connection.scalar(
            select(feedback.c.rating).where(feedback.c.request_id == request_id)
        )
    return (str(status) if status else None, str(rating) if rating else None)


async def _recorded(
    databases: Databases,
    user_id: uuid.UUID,
    status: RequestStatus,
    step_kind: StepKind,
    error_type: ErrorType,
) -> uuid.UUID:
    """A question that ended in `status`, with one failed step of this kind and error."""
    at = datetime.now(UTC)
    is_refused = status == RequestStatus.REFUSED
    record = request(at, RequestStatus.FAILED if is_refused else status, user_id)
    if is_refused:  # a refused request always names why, which the factory doesn't
        refused = {"status": status, "refusal_reason": RefusalReason.RATE_LIMITED}
        record = RequestRecord.model_validate(record.model_dump() | refused)
    failed_step = StepRecord(
        step_id=uuid.uuid4(),
        request_id=record.request_id,
        attempt=1,
        step_kind=step_kind,
        status=StepStatus.FAILED,
        error_type=error_type,
        latency_ms=5,
        started_at=at,
        updated_at=at,
    )
    async with databases.owner.begin() as connection:
        await record_requests(connection, [record])
        await record_steps(connection, [failed_step])
    return record.request_id


async def test_an_answer_shown_with_the_warning_can_be_rated_and_stays_failed(
    databases: Databases,
) -> None:
    me = await add_person(databases.app)
    warned = await _warned_answer(databases, me)
    assert await _rate(databases, me, warned) == 200
    assert await _status_and_rating(databases, warned) == ("failed", "down")


async def test_someone_elses_warned_answer_cannot_be_rated(databases: Databases) -> None:
    me, someone = await add_person(databases.app), await add_person(databases.app)
    theirs = await _warned_answer(databases, someone)
    assert await _rate(databases, me, theirs) == 404
    assert await _status_and_rating(databases, theirs) == ("failed", None)


async def test_a_provider_failure_cannot_be_rated(databases: Databases) -> None:
    me = await add_person(databases.app)
    await _ask(databases, me, services_with(failing_model()))
    async with databases.owner.connect() as connection:
        failed = await connection.scalar(select(requests.c.request_id))
    assert failed is not None
    assert await _rate(databases, me, failed) == 404


@pytest.mark.parametrize(
    ("status", "step_kind", "error_type"),
    [
        # A model call that broke or timed out: no answer was shown.
        (RequestStatus.FAILED, StepKind.GENERATE, ErrorType.MODEL_ERROR),
        (RequestStatus.FAILED, StepKind.GENERATE, ErrorType.TIMEOUT),
        # The stream was cut before the end: the grounding step never ran.
        (RequestStatus.FAILED, StepKind.GENERATE, ErrorType.CANCELLED),
        # The grounding step failed in another way than ungrounded.
        (RequestStatus.FAILED, StepKind.GROUNDING_CHECK, ErrorType.DATABASE_ERROR),
        # Ungrounded is the grounding check's error only.
        (RequestStatus.FAILED, StepKind.GENERATE, ErrorType.UNGROUNDED),
        # Ungrounded, yet not ended as a warned answer is.
        (RequestStatus.REFUSED, StepKind.GROUNDING_CHECK, ErrorType.UNGROUNDED),
        (RequestStatus.RUNNING, StepKind.GROUNDING_CHECK, ErrorType.UNGROUNDED),
    ],
)
async def test_a_failure_that_showed_no_warned_answer_cannot_be_rated(
    databases: Databases, status: RequestStatus, step_kind: StepKind, error_type: ErrorType
) -> None:
    me = await add_person(databases.app)
    recorded = await _recorded(databases, me, status, step_kind, error_type)
    # A warned answer of theirs beside it lends it nothing.
    warned = StepKind.GROUNDING_CHECK, ErrorType.UNGROUNDED
    await _recorded(databases, me, RequestStatus.FAILED, *warned)
    assert await _rate(databases, me, recorded) == 404
