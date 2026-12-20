"""A failed run as the classifier sees it: metadata only, never content (N4).

Arthur labels from a summary that also shows the synthetic question (safe:
eval content is synthetic). The classifier never gets it: in production it
reads the warehouse, which holds no questions at all.
"""

from dataclasses import dataclass
from typing import NotRequired, TypedDict

import duckdb


class BenchmarkStep(TypedDict):
    """One step of a failed run in the benchmark's failed_runs.json."""

    step_kind: str
    attempt: int
    status: str
    error_type: str | None  # None for a step that didn't fail
    latency_ms: int
    model: NotRequired[str | None]  # the model it called; the classifier doesn't read it


class BenchmarkRun(TypedDict):
    """One failed run in failed_runs.json (scripts/bench_failed_runs.py), with its synthetic
    question, which the classifier drops."""

    request_id: str
    context: str  # "personal" or "business"
    question_kind: str
    question: str
    steps: list[BenchmarkStep]
    kind: NotRequired[str]  # the request's kind; the benchmark leaves it out, as it only asks


@dataclass(frozen=True)
class Step:
    step_kind: str
    attempt: int
    status: str
    error_type: str | None
    latency_ms: int


@dataclass(frozen=True)
class FailedRun:
    request_id: str
    kind: str
    context: str
    steps: tuple[Step, ...]

    def failed_error_type(self) -> str | None:
        """The error type of the last failed step: what the rule baseline reads."""
        failed = [step.error_type for step in self.steps if step.status == "failed"]
        return failed[-1] if failed else None


def describe(run: FailedRun) -> str:
    """The run as text for the model: the request, then each step and how it ended."""
    lines = [f"This {run.kind} request ({run.context}) failed.", "Steps, in order:"]
    for step in run.steps:
        ending = "ok" if step.status == "succeeded" else f"FAILED: {step.error_type}"
        lines.append(f"- {step.step_kind} (attempt {step.attempt}): {ending}, {step.latency_ms} ms")
    return "\n".join(lines)


def from_benchmark(run: BenchmarkRun) -> FailedRun:
    """A run from the benchmark's failed_runs.json; its question is dropped here."""
    steps = tuple(
        Step(
            step_kind=str(step["step_kind"]),
            attempt=int(step["attempt"]),
            status=str(step["status"]),
            error_type=step.get("error_type"),
            latency_ms=int(step["latency_ms"]),
        )
        for step in run["steps"]
    )
    return FailedRun(
        str(run["request_id"]), str(run.get("kind", "ask")), str(run["context"]), steps
    )


FAILED_STEPS_SQL = """
SELECT r.request_id::varchar, r.kind, r.context,
       s.step_kind, s.attempt, s.status, s.error_type, s.latency_ms
FROM fct_requests r
JOIN fct_steps s USING (request_id)
WHERE r.status = 'failed'
ORDER BY r.request_id, s.step_id
"""


def load_failed_runs(warehouse: duckdb.DuckDBPyConnection) -> list[FailedRun]:
    """Every failed request in the warehouse's facts, with its steps in order."""
    runs: dict[str, FailedRun] = {}
    for request_id, kind, context, *step in warehouse.execute(FAILED_STEPS_SQL).fetchall():
        current = runs.get(request_id) or FailedRun(request_id, kind, context, ())
        new_step = Step(step[0], int(step[1]), step[2], step[3], int(step[4] or 0))
        runs[request_id] = FailedRun(request_id, kind, context, (*current.steps, new_step))
    return list(runs.values())
