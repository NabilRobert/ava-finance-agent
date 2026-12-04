"""Small builders for test rows, so each test states only what it cares about."""

import uuid
from datetime import UTC, datetime, timedelta

from ava.ids import uuid7
from ava.metadata.records import RequestRecord, StepRecord
from ava.metadata.vocabulary import RequestKind, RequestStatus, StepKind, StepStatus

T0 = datetime(2026, 12, 1, tzinfo=UTC)


def request(
    at: datetime = T0,
    status: RequestStatus = RequestStatus.SUCCEEDED,
    user_id: uuid.UUID | None = None,
    business_id: uuid.UUID | None = None,
) -> RequestRecord:
    """An ask request that started at `at`; a finished one was last written a second later."""
    finished = at + timedelta(seconds=1) if status != RequestStatus.RUNNING else None
    return RequestRecord(
        request_id=uuid7(at),
        user_id=user_id or uuid.uuid4(),
        business_id=business_id,
        kind=RequestKind.ASK,
        status=status,
        started_at=at,
        finished_at=finished,
        updated_at=finished or at,
    )


def step(parent: RequestRecord) -> StepRecord:
    return StepRecord(
        step_id=uuid7(parent.started_at),
        request_id=parent.request_id,
        attempt=1,
        step_kind=StepKind.GATE,
        status=StepStatus.SUCCEEDED,
        latency_ms=3,
        started_at=parent.started_at,
        updated_at=parent.started_at,
    )
