"""Simulates one request from gate to finish, as the steps Ava would record.

The rates below are assumptions chosen so every mart has something to show:
a few refusals, some cache hits, retries that sometimes rescue a run, and a
handful of failures of each kind. During the burst hour the model is slower
and times out more, and more questions are shed as overloaded (phase 4, 6).
"""

import random
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from ava.ids import uuid7
from ava.limits.pricing import ANSWER_MODEL, EMBEDDING_MODEL, estimate_cost_microusd
from ava.metadata.records import FeedbackRecord, RequestRecord, StepRecord
from ava.metadata.vocabulary import (
    DocumentType,
    ErrorType,
    Rating,
    RefusalReason,
    RequestKind,
    RequestStatus,
    StepKind,
    StepStatus,
)

ASK_SHARE = 0.7
REFUSAL_RATE = 0.03
BURST_OVERLOAD_RATE = 0.15  # questions shed during the burst hour
CACHE_HIT_RATE = 0.15
UNGROUNDED_RATE = 0.03
FEEDBACK_RATE = 0.25
THUMBS_UP_RATE = 0.85
TIMEOUT_RATE = 0.02
BURST_TIMEOUT_RATE = 0.15
BURST_SLOWDOWN = 1.6
MAX_GENERATE_ATTEMPTS = 3  # the first try plus 2 retries (phase 4, "Retries")
RETRY_WAITS = (timedelta(seconds=1), timedelta(seconds=4))
GENERATE_TIMEOUT_MS = 12_000
GATE_REFUSALS = (
    RefusalReason.MISSING_KEY,
    RefusalReason.MISSING_TRANSACTION_FIELDS,
    RefusalReason.UNKNOWN_USER,
    RefusalReason.NOT_A_MEMBER,
)
FILE_REFUSALS = (RefusalReason.FILE_TOO_LARGE, RefusalReason.UNSUPPORTED_FILE_TYPE)


@dataclass(frozen=True)
class Caller:
    user_id: uuid.UUID
    business_id: uuid.UUID | None


@dataclass(frozen=True)
class SimulatedRun:
    request: RequestRecord
    steps: list[StepRecord]
    feedback: FeedbackRecord | None


@dataclass(frozen=True)
class ModelUse:
    """Which model a step called, and how many tokens went in and out."""

    model: str | None
    input_tokens: int = 0
    output_tokens: int = 0


NO_MODEL = ModelUse(model=None)


@dataclass
class Run:
    """One request's steps, laid out on a running clock."""

    rng: random.Random
    request_id: uuid.UUID
    clock: datetime
    slowdown: float
    steps: list[StepRecord] = field(default_factory=list[StepRecord])

    def chance(self, rate: float) -> bool:
        return self.rng.random() < rate

    def latency_ms(self, typical_ms: float) -> int:
        return max(1, round(self.rng.lognormvariate(0, 0.4) * typical_ms * self.slowdown))

    def add(
        self,
        kind: StepKind,
        latency_ms: int,
        error: ErrorType | None = None,
        attempt: int = 1,
        usage: ModelUse | None = None,
    ) -> bool:
        """Records one step and moves the clock past it; True if the step succeeded."""
        usage = usage or NO_MODEL
        finished = self.clock + timedelta(milliseconds=latency_ms)
        self.steps.append(
            StepRecord(
                step_id=uuid7(self.clock, self.rng.getrandbits(74)),
                request_id=self.request_id,
                attempt=attempt,
                step_kind=kind,
                status=StepStatus.FAILED if error else StepStatus.SUCCEEDED,
                error_type=error,
                latency_ms=latency_ms,
                input_tokens=usage.input_tokens,
                output_tokens=usage.output_tokens,
                model=usage.model,
                estimated_cost_microusd=estimate_cost_microusd(
                    usage.model, usage.input_tokens, usage.output_tokens
                ),
                started_at=self.clock,
                updated_at=finished,
            )
        )
        self.clock = finished
        return error is None


def _generate_with_retries(run: Run, timeout_rate: float) -> bool:
    """The model step: a timeout is retried up to twice, waiting 1 s then 4 s."""
    for attempt in range(1, MAX_GENERATE_ATTEMPTS + 1):
        input_tokens = run.rng.randint(800, 2500)
        if run.chance(timeout_rate):
            usage = ModelUse(ANSWER_MODEL, input_tokens)
            run.add(StepKind.GENERATE, GENERATE_TIMEOUT_MS, ErrorType.TIMEOUT, attempt, usage)
            if attempt < MAX_GENERATE_ATTEMPTS:
                run.clock += RETRY_WAITS[attempt - 1]
            continue
        output_tokens = run.rng.randint(80, 400)
        latency = run.latency_ms(400 + 18 * output_tokens)
        usage = ModelUse(ANSWER_MODEL, input_tokens, output_tokens)
        run.add(StepKind.GENERATE, latency, None, attempt, usage)
        return True
    return False


def _ask(run: Run, timeout_rate: float) -> tuple[RequestStatus, bool]:
    """A question: cache, route, fetch, answer, check. Returns the status and cache hit."""
    if run.chance(CACHE_HIT_RATE):
        run.add(StepKind.CACHE_LOOKUP, run.latency_ms(4))
        return RequestStatus.SUCCEEDED, True
    run.add(StepKind.CACHE_LOOKUP, run.latency_ms(4))
    run.add(StepKind.ROUTE, run.latency_ms(30))
    retrieval_error = run.rng.choices(
        [None, ErrorType.TOOL_ERROR, ErrorType.EMPTY_RETRIEVAL], weights=[0.97, 0.01, 0.02]
    )[0]
    if not run.add(StepKind.FIND_ENTRIES, run.latency_ms(60), retrieval_error):
        return RequestStatus.FAILED, False
    if run.chance(0.5):
        question_embedding = ModelUse(EMBEDDING_MODEL, run.rng.randint(10, 60))
        run.add(StepKind.SEARCH_HELP, run.latency_ms(80), usage=question_embedding)
    if not _generate_with_retries(run, timeout_rate):
        return RequestStatus.FAILED, False
    grounding_error = ErrorType.UNGROUNDED if run.chance(UNGROUNDED_RATE) else None
    if not run.add(StepKind.GROUNDING_CHECK, run.latency_ms(40), grounding_error):
        return RequestStatus.FAILED, False
    if run.chance(0.3):
        run.add(StepKind.LIST_PHOTOS, run.latency_ms(15))
    return RequestStatus.SUCCEEDED, False


def _attach(run: Run) -> RequestStatus:
    """Storing a file: check it, shrink an image, encrypt, store. No model (D10)."""
    run.add(StepKind.CHECK_FILE, run.latency_ms(5))
    if run.chance(0.85):
        run.add(StepKind.SHRINK, run.latency_ms(120))
    run.add(StepKind.ENCRYPT, run.latency_ms(10))
    store_error = ErrorType.DATABASE_ERROR if run.chance(0.005) else None
    if not run.add(StepKind.STORE, run.latency_ms(25), store_error):
        return RequestStatus.FAILED
    return RequestStatus.SUCCEEDED


def _refusal(run: Run, kind: RequestKind, is_burst: bool) -> RefusalReason | None:
    if kind == RequestKind.ASK and is_burst and run.chance(BURST_OVERLOAD_RATE):
        return RefusalReason.OVERLOADED
    if not run.chance(REFUSAL_RATE):
        return None
    reasons = GATE_REFUSALS + (FILE_REFUSALS if kind == RequestKind.ATTACH else ())
    return run.rng.choice(reasons)


def simulate_run(
    rng: random.Random, caller: Caller, started_at: datetime, is_burst: bool
) -> SimulatedRun:
    """One request, with its steps and maybe a thumb from the user afterwards."""
    run = Run(
        rng, uuid7(started_at, rng.getrandbits(74)), started_at, BURST_SLOWDOWN if is_burst else 1.0
    )
    kind = RequestKind.ASK if run.chance(ASK_SHARE) else RequestKind.ATTACH
    document_type = rng.choice(list(DocumentType)) if kind == RequestKind.ATTACH else None
    refusal = _refusal(run, kind, is_burst)
    run.add(StepKind.GATE, run.latency_ms(3))
    cache_hit: bool | None = None
    if refusal is not None:
        status = RequestStatus.REFUSED
    elif kind == RequestKind.ASK:
        status, cache_hit = _ask(run, BURST_TIMEOUT_RATE if is_burst else TIMEOUT_RATE)
    else:
        status = _attach(run)
    outcome = Outcome(kind, status, refusal, document_type, cache_hit)
    request = finished_request(run, caller, started_at, outcome)
    return SimulatedRun(request, run.steps, _maybe_feedback(run, request))


@dataclass(frozen=True)
class Outcome:
    """How a simulated request ended."""

    kind: RequestKind
    status: RequestStatus
    refusal: RefusalReason | None = None
    document_type: DocumentType | None = None
    cache_hit: bool | None = None


def finished_request(
    run: Run, caller: Caller, started_at: datetime, outcome: Outcome
) -> RequestRecord:
    """The request row for a finished run, as Ava writes it at the end."""
    return RequestRecord(
        request_id=run.request_id,
        user_id=caller.user_id,
        business_id=caller.business_id,
        kind=outcome.kind,
        document_type=outcome.document_type,
        status=outcome.status,
        refusal_reason=outcome.refusal,
        cache_hit=outcome.cache_hit,
        trace_id=f"{run.rng.getrandbits(128):032x}",
        started_at=started_at,
        finished_at=run.clock,
        updated_at=run.clock,
    )


def _maybe_feedback(run: Run, request: RequestRecord) -> FeedbackRecord | None:
    answered = request.kind == RequestKind.ASK and request.status == RequestStatus.SUCCEEDED
    if not answered or not run.chance(FEEDBACK_RATE):
        return None
    rating = Rating.UP if run.chance(THUMBS_UP_RATE) else Rating.DOWN
    given_at = run.clock + timedelta(seconds=run.rng.randint(5, 600))
    return FeedbackRecord(request_id=request.request_id, rating=rating, updated_at=given_at)
