"""Keeps the benchmark's failed runs for labelling (D3; phase 3: 40-50 failed local runs).

Before the benchmark drops its database, each failed request's metadata (kind, context, its
steps with their errors, attempts and timings) is saved with the synthetic question that was
asked. The question is made up (src/world/questions.py), so it is safe to read; the
classifier itself will see only the metadata (P8).
"""

import json
from pathlib import Path
from typing import Any

from bench_database import role_url
from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine

from ava.metadata.tables import requests, steps
from world.questions import Question

OUTPUT = Path("data/benchmark/failed_runs.json")
STEP_FIELDS = ("step_kind", "attempt", "status", "error_type", "latency_ms", "model")


async def _failed_requests(database: str, ids: list[str]) -> list[dict[str, Any]]:
    engine = create_async_engine(role_url("ava_app", database))
    try:
        async with engine.connect() as connection:
            failed = await connection.execute(
                select(requests.c.request_id, requests.c.kind, requests.c.business_id)
                .where(requests.c.request_id.in_(ids), requests.c.status == "failed")
                .order_by(requests.c.request_id)
            )
            runs = [dict(row._mapping) for row in failed]  # pyright: ignore[reportPrivateUsage]
            for run in runs:
                rows = await connection.execute(
                    select(*(steps.c[name] for name in STEP_FIELDS))
                    .where(steps.c.request_id == run["request_id"])
                    .order_by(steps.c.started_at)
                )
                run["steps"] = [dict(row._mapping) for row in rows]  # pyright: ignore[reportPrivateUsage]
    finally:
        await engine.dispose()
    return runs


async def save_failed_runs(database: str, asked: dict[str, Question]) -> int:
    """Writes every failed run among `asked` (request id -> question); returns how many."""
    runs = await _failed_requests(database, list(asked))
    kept = [
        {
            "request_id": str(run["request_id"]),
            "context": "business" if run["business_id"] else "personal",
            "question_kind": asked[str(run["request_id"])].kind,
            "question": asked[str(run["request_id"])].text,
            "steps": run["steps"],
        }
        for run in runs
    ]
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(kept, indent=1, default=str))
    return len(kept)
