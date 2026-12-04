"""Records what happens to one request as metadata: the request row and a row per step.

Each step is timed, and a failure inside it becomes the step's error type.
The rows go through Ava's metadata writer, the only code that writes them.
"""

import asyncio
import time
import uuid
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncConnection

from ava.ids import uuid7
from ava.metadata.records import RequestRecord, StepRecord
from ava.metadata.vocabulary import (
    DocumentType,
    ErrorType,
    RefusalReason,
    RequestKind,
    RequestStatus,
    StepKind,
    StepStatus,
)
from ava.metadata.writer import record_requests, record_steps
from ava.pricing import estimate_cost_microusd


class StepFailedError(Exception):
    """Raised inside a step to record it as failed with a known error type."""

    def __init__(self, error_type: ErrorType) -> None:
        super().__init__(error_type.value)
        self.error_type = error_type


@dataclass(frozen=True)
class ModelUsage:
    model: str
    input_tokens: int
    output_tokens: int


@dataclass(frozen=True)
class _OpenStep:
    kind: StepKind
    attempt: int
    started_at: datetime
    began: float  # perf_counter at the start, for the latency


@dataclass
class Recorder:
    user_id: uuid.UUID
    business_id: uuid.UUID | None
    kind: RequestKind
    document_type: DocumentType | None = None
    request_id: uuid.UUID = field(default_factory=uuid7)
    started_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    steps: list[StepRecord] = field(default_factory=list[StepRecord])

    @contextmanager
    def step(self, kind: StepKind, attempt: int = 1) -> Generator[list[ModelUsage]]:
        """Times the block; append a ModelUsage to the yielded list to record tokens and cost."""
        opened = _OpenStep(kind, attempt, datetime.now(UTC), time.perf_counter())
        usage: list[ModelUsage] = []
        error: ErrorType | None = None
        try:
            yield usage
        except StepFailedError as failure:
            error = failure.error_type
            raise
        except (asyncio.CancelledError, GeneratorExit):
            # Abandoned, not succeeded: cancellation is a BaseException, so it needs its own arm.
            error = ErrorType.CANCELLED
            raise
        finally:
            self._add_step(opened, usage, error)

    def _add_step(
        self, opened: "_OpenStep", usage: list[ModelUsage], error: ErrorType | None
    ) -> None:
        model = usage[0] if usage else None
        tokens_in, tokens_out = (model.input_tokens, model.output_tokens) if model else (0, 0)
        self.steps.append(
            StepRecord(
                step_id=uuid7(),
                request_id=self.request_id,
                attempt=opened.attempt,
                step_kind=opened.kind,
                status=StepStatus.FAILED if error else StepStatus.SUCCEEDED,
                error_type=error,
                latency_ms=round((time.perf_counter() - opened.began) * 1000),
                input_tokens=tokens_in,
                output_tokens=tokens_out,
                model=model.model if model else None,
                estimated_cost_microusd=estimate_cost_microusd(
                    model.model if model else None, tokens_in, tokens_out
                ),
                started_at=opened.started_at,
                updated_at=datetime.now(UTC),
            )
        )

    def request_record(
        self,
        status: RequestStatus,
        refusal: RefusalReason | None = None,
        cache_hit: bool | None = None,
    ) -> RequestRecord:
        finished_at = None if status == RequestStatus.RUNNING else datetime.now(UTC)
        return RequestRecord(
            request_id=self.request_id,
            user_id=self.user_id,
            business_id=self.business_id,
            kind=self.kind,
            document_type=self.document_type,
            status=status,
            refusal_reason=refusal,
            cache_hit=cache_hit,
            started_at=self.started_at,
            finished_at=finished_at,
            updated_at=finished_at or self.started_at,
        )

    async def save(self, connection: AsyncConnection, record: RequestRecord) -> None:
        """Writes the request row, then any steps not yet written."""
        await record_requests(connection, [record])
        await record_steps(connection, self.steps)
        self.steps = []
