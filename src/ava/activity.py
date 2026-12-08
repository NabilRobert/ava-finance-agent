"""What Ava did, for the admin's dashboard (D33): requests, their steps and their grades.

Metadata only, as the pipeline sees it: kinds, outcomes, timings, tokens, cost and
grades, never a question, an answer or an entry. A person shows as a short tag from
their id, enough to tell requests apart, not to say who they are.
"""

import uuid
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import ColumnElement, Float, cast, func, or_, select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.activity_details import shown_details
from ava.budget import spent_microusd
from ava.metadata.tables import feedback, grades, requests, steps

TAG_LENGTH = 6  # "3f2a6c": tells requests apart without naming anyone
MILLISECONDS = 1000


@dataclass(frozen=True)
class ActivityQuery:
    since: datetime
    limit: int
    kind: str | None = None
    only_problems: bool = False  # failed, refused, or a grade that didn't pass


def _latency_ms() -> ColumnElement[float]:
    seconds = func.extract("epoch", requests.c.finished_at - requests.c.started_at)
    return cast(seconds * MILLISECONDS, Float)


async def _counts(connection: AsyncConnection, since: datetime) -> list[dict[str, Any]]:
    rows = await connection.execute(
        select(requests.c.kind, requests.c.status, func.count())
        .where(requests.c.started_at >= since)
        .group_by(requests.c.kind, requests.c.status)
    )
    return [{"kind": kind, "status": status, "count": count} for kind, status, count in rows]


async def _refusals(connection: AsyncConnection, since: datetime) -> dict[str, int]:
    rows = await connection.execute(
        select(requests.c.refusal_reason, func.count())
        .where(requests.c.started_at >= since, requests.c.refusal_reason.is_not(None))
        .group_by(requests.c.refusal_reason)
    )
    return {str(reason): count for reason, count in rows}


async def _grade_rates(connection: AsyncConnection, since: datetime) -> list[dict[str, Any]]:
    passed = func.count().filter(grades.c.passed)
    rows = await connection.execute(
        select(grades.c.grader, func.count(), passed, func.avg(grades.c.score))
        .join(requests, requests.c.request_id == grades.c.request_id)
        .where(requests.c.started_at >= since)
        .group_by(grades.c.grader)
    )
    return [
        {
            "grader": grader,
            "graded": total,
            "passed": passed_count,
            "average_score": None if average is None else round(float(average), 2),
        }
        for grader, total, passed_count, average in rows
    ]


async def _feedback(connection: AsyncConnection, since: datetime) -> dict[str, int]:
    rows = await connection.execute(
        select(feedback.c.rating, func.count())
        .join(requests, requests.c.request_id == feedback.c.request_id)
        .where(requests.c.started_at >= since)
        .group_by(feedback.c.rating)
    )
    return {str(rating): count for rating, count in rows}


async def summary(connection: AsyncConnection, since: datetime) -> dict[str, Any]:
    median = func.percentile_cont(0.5).within_group(_latency_ms())
    answer_median = await connection.scalar(
        select(median).where(
            requests.c.kind == "ask",
            requests.c.status == "succeeded",
            requests.c.started_at >= since,
        )
    )
    cost = await connection.scalar(
        select(func.coalesce(func.sum(steps.c.estimated_cost_microusd), 0)).where(
            steps.c.started_at >= since
        )
    )
    hits = await connection.execute(
        select(func.count().filter(requests.c.cache_hit), func.count()).where(
            requests.c.kind == "ask", requests.c.started_at >= since
        )
    )
    cache_hits, asks = hits.one()
    return {
        "requests": await _counts(connection, since),
        "refusals": await _refusals(connection, since),
        "cost_microusd": int(cost or 0),
        "spent_today_microusd": await spent_microusd(connection),
        "answer_median_ms": None if answer_median is None else round(answer_median),
        "cache_hits": cache_hits,
        "asks": asks,
        "grades": await _grade_rates(connection, since),
        "feedback": await _feedback(connection, since),
    }


def _problem() -> ColumnElement[bool]:
    failed_grade = (
        select(grades.c.request_id)
        .where(grades.c.request_id == requests.c.request_id, grades.c.passed.is_(False))
        .exists()
    )
    return or_(requests.c.status.in_(("failed", "refused")), failed_grade)


async def _request_rows(connection: AsyncConnection, query: ActivityQuery) -> list[Any]:
    conditions: list[ColumnElement[bool]] = [requests.c.started_at >= query.since]
    if query.kind:
        conditions.append(requests.c.kind == query.kind)
    if query.only_problems:
        conditions.append(_problem())
    statement = (
        select(requests, _latency_ms().label("latency_ms"))
        .where(*conditions)
        .order_by(requests.c.started_at.desc())
        .limit(query.limit)
    )
    return list((await connection.execute(statement)).mappings())


async def _children(
    connection: AsyncConnection, table: Any, request_ids: list[uuid.UUID]
) -> dict[uuid.UUID, list[dict[str, Any]]]:
    """Each request's steps or grades, in the order they happened."""
    rows = await connection.execute(
        select(table)
        .where(table.c.request_id.in_(request_ids))
        .order_by(table.c.updated_at if table is grades else table.c.started_at)
    )
    by_request: dict[uuid.UUID, list[dict[str, Any]]] = defaultdict(list)
    for row in rows.mappings():
        kept = {key: value for key, value in row.items() if key not in ("schema_version",)}
        by_request[row["request_id"]].append(kept)
    return by_request


def _tag(user_id: uuid.UUID | None) -> str | None:
    return None if user_id is None else user_id.hex[:TAG_LENGTH]


@dataclass(frozen=True)
class AdminViewer:
    """The admin looking: requests that may show in full do (activity_details.py)."""

    user_id: uuid.UUID
    master_key: bytes


async def recent(
    connection: AsyncConnection, query: ActivityQuery, viewer: AdminViewer | None = None
) -> list[dict[str, Any]]:
    rows = await _request_rows(connection, query)
    request_ids = [row["request_id"] for row in rows]
    step_rows = await _children(connection, steps, request_ids)
    grade_rows = await _children(connection, grades, request_ids)
    details = (
        await shown_details(connection, viewer.master_key, viewer.user_id, rows) if viewer else {}
    )
    return [
        {
            "request_id": row["request_id"],
            "kind": row["kind"],
            "status": row["status"],
            "refusal_reason": row["refusal_reason"],
            "cache_hit": row["cache_hit"],
            "started_at": row["started_at"],
            "latency_ms": None if row["latency_ms"] is None else round(row["latency_ms"]),
            "trace_id": row["trace_id"],
            "who": _tag(row["user_id"]),
            "for_business": row["business_id"] is not None,
            "steps": step_rows.get(row["request_id"], []),
            "grades": grade_rows.get(row["request_id"], []),
            "details": details.get(row["request_id"]),  # only where it may show (activity_details)
        }
        for row in rows
    ]
