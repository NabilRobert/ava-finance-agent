"""Keeps the benchmark's failed runs for labelling (D3; phase 3: 40-50 failed local runs).

Before the benchmark drops its database, each failed request's metadata (kind, context, its
steps with their errors, attempts and timings) is saved with the synthetic question that was
asked. The question is made up (src/world/questions.py), so it is safe to read; the
classifier itself will see only the metadata (P8).
"""

import json
import uuid
from dataclasses import dataclass
from pathlib import Path

from bench_database import role_url
from sqlalchemy import Row, select
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine

from ava.metadata.tables import requests, steps
from pipeline.classifier.runs import BenchmarkRun, BenchmarkStep
from world.questions import Question

OUTPUT = Path("data/benchmark/failed_runs.json")
STEP_COLUMNS = (
    steps.c.step_kind,
    steps.c.attempt,
    steps.c.status,
    steps.c.error_type,
    steps.c.latency_ms,
    steps.c.model,
)


@dataclass(frozen=True)
class _FailedRequest:
    """A failed request and its steps, as read back before the database is dropped."""

    request_id: uuid.UUID
    business_id: uuid.UUID | None  # None for a personal request
    steps: list[BenchmarkStep]


def _step_of(row: Row[str, int, str, str | None, int, str | None]) -> BenchmarkStep:
    return {
        "step_kind": row.step_kind,
        "attempt": row.attempt,
        "status": row.status,
        "error_type": row.error_type,
        "latency_ms": row.latency_ms,
        "model": row.model,
    }


async def _steps_of(connection: AsyncConnection, request_id: uuid.UUID) -> list[BenchmarkStep]:
    rows = await connection.execute(
        select(*STEP_COLUMNS).where(steps.c.request_id == request_id).order_by(steps.c.started_at)
    )
    return [_step_of(row) for row in rows]


async def _failed_requests(database: str, ids: list[str]) -> list[_FailedRequest]:
    engine = create_async_engine(role_url("ava_app", database))
    try:
        async with engine.connect() as connection:
            failed = await connection.execute(
                select(requests.c.request_id, requests.c.kind, requests.c.business_id)
                .where(requests.c.request_id.in_(ids), requests.c.status == "failed")
                .order_by(requests.c.request_id)
            )
            runs: list[_FailedRequest] = []
            for request in failed.all():
                request_steps = await _steps_of(connection, request.request_id)
                runs.append(_FailedRequest(request.request_id, request.business_id, request_steps))
    finally:
        await engine.dispose()
    return runs


async def save_failed_runs(database: str, asked: dict[str, Question]) -> int:
    """Writes every failed run among `asked` (request id -> question); returns how many."""
    runs = await _failed_requests(database, list(asked))
    kept: list[BenchmarkRun] = [
        {
            "request_id": str(run.request_id),
            "context": "business" if run.business_id else "personal",
            "question_kind": asked[str(run.request_id)].kind,
            "question": asked[str(run.request_id)].text,
            "steps": run.steps,
        }
        for run in runs
    ]
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(kept, indent=1, default=str))
    return len(kept)
