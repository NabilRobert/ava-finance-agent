"""Records what happens to one request as metadata: the request row and a row per step.

Each step is timed, and a failure inside it becomes the step's error type.
The rows go through Ava's metadata writer, the only code that writes them.

Each step is also a span (`ava <step>`) under the request's, so agent-observability's
viewer shows Ava's work step by step (D33): its kind, tokens, cost and error type, and
never the text. A failed model call adds the provider's HTTP status and short error code,
to the span and the log (request/provider_failure.py). The span is started but not made
current: Ask's step brackets a streamed answer, and a context made current across those
yields can't be detached cleanly.
"""

import asyncio
import logging
import time
import uuid
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime

from opentelemetry import trace
from opentelemetry.trace import Span, Status, StatusCode
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.ids import uuid7
from ava.limits.pricing import estimate_cost_microusd
from ava.metadata.records import RequestRecord, StepRecord
from ava.metadata.vocabulary import (
    ChatChannel,
    DocumentType,
    ErrorType,
    RefusalReason,
    RequestKind,
    RequestStatus,
    StepKind,
    StepStatus,
)
from ava.metadata.writer import record_channel, record_requests, record_steps
from ava.request.channel import current_channel
from ava.request.provider_failure import ProviderFailure, provider_failure

tracer = trace.get_tracer("ava")
log = logging.getLogger(__name__)


class StepFailedError(Exception):
    """Raised inside a step to record it as failed with a known error type, and for a failed
    model call, what the provider answered (None: no provider answer, or not a model step)."""

    def __init__(self, error_type: ErrorType, provider: ProviderFailure | None = None) -> None:
        super().__init__(error_type.value)
        self.error_type = error_type
        self.provider = provider


def failed_model_step(error: BaseException) -> StepFailedError:
    """A model call's failure as a failed step, logged with the provider's status and short
    code: only the exception's type was kept, so a 402, a 429 and a 500 looked the same."""
    failure = StepFailedError(model_error_type(error), provider_failure(error))
    status = failure.provider.status_code if failure.provider else None
    code = failure.provider.error_code if failure.provider else None
    log.warning(
        "model_call_failed error_type=%s status=%s provider_code=%s",
        failure.error_type.value,
        status,
        code,
    )
    return failure


def model_error_type(error: BaseException) -> ErrorType:
    """A timeout anywhere in the chain is a timeout: PydanticAI wraps it in ModelAPIError."""
    cause: BaseException | None = error
    while cause is not None:
        if isinstance(cause, TimeoutError) or type(cause).__name__ == "APITimeoutError":
            return ErrorType.TIMEOUT
        cause = cause.__cause__ or cause.__context__
    return ErrorType.MODEL_ERROR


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


def _current_trace_id() -> str | None:
    """The trace this request belongs to, so a request row links to its trace (D33)."""
    context = trace.get_current_span().get_span_context()
    return format(context.trace_id, "032x") if context.is_valid else None


def _describe(span: Span, request_kind: RequestKind, step: StepRecord) -> None:
    """The step's metadata on its span: what it was, what it cost, how it failed."""
    span.set_attributes(
        {
            "ava.request.kind": str(request_kind),
            "ava.step.kind": str(step.step_kind),
            "ava.step.attempt": step.attempt,
        }
    )
    if step.model is not None:
        span.set_attributes(
            {
                "gen_ai.request.model": step.model,
                "gen_ai.usage.input_tokens": step.input_tokens,
                "gen_ai.usage.output_tokens": step.output_tokens,
                "ava.cost_microusd": step.estimated_cost_microusd,
            }
        )
    if step.error_type is not None:
        span.set_attribute("error.type", str(step.error_type))
        span.set_status(Status(StatusCode.ERROR))


def _describe_provider(span: Span, provider: ProviderFailure | None) -> None:
    if provider is None:
        return
    span.set_attribute("http.response.status_code", provider.status_code)
    if provider.error_code is not None:
        span.set_attribute("ava.provider.error_code", provider.error_code)


@dataclass
class Recorder:
    user_id: uuid.UUID
    business_id: uuid.UUID | None
    kind: RequestKind
    document_type: DocumentType | None = None
    request_id: uuid.UUID = field(default_factory=uuid7)
    started_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    steps: list[StepRecord] = field(default_factory=list[StepRecord])
    trace_id: str | None = field(default_factory=_current_trace_id)
    # The call's channel (request/channel.py); None when it named none, or for Ava's own jobs.
    channel: ChatChannel | None = field(default_factory=current_channel)

    @contextmanager
    def step(self, kind: StepKind, attempt: int = 1) -> Generator[list[ModelUsage]]:
        """Times the block; append a ModelUsage to the yielded list to record tokens and cost."""
        opened = _OpenStep(kind, attempt, datetime.now(UTC), time.perf_counter())
        usage: list[ModelUsage] = []
        error: ErrorType | None = None
        provider: ProviderFailure | None = None
        # No exception text on the span, as everywhere in Ava (telemetry.py).
        span = tracer.start_span(
            f"ava {kind}", record_exception=False, set_status_on_exception=False
        )
        try:
            yield usage
        except StepFailedError as failure:
            error, provider = failure.error_type, failure.provider
            raise
        except (asyncio.CancelledError, GeneratorExit):
            # Abandoned, not succeeded: cancellation is a BaseException, so it needs its own arm.
            error = ErrorType.CANCELLED
            raise
        finally:
            self._add_step(opened, usage, error)
            _describe(span, self.kind, self.steps[-1])
            _describe_provider(span, provider)
            span.end()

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
            trace_id=self.trace_id,
            started_at=self.started_at,
            finished_at=finished_at,
            updated_at=finished_at or self.started_at,
        )

    async def save(self, connection: AsyncConnection, record: RequestRecord) -> None:
        """Writes the request row and its channel, then any steps not yet written."""
        await record_requests(connection, [record])
        if self.channel is not None:
            await record_channel(connection, self.request_id, self.channel)
        await record_steps(connection, self.steps)
        self.steps = []
