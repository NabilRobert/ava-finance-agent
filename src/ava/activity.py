"""What Ava did, for the admin's dashboard (D33): requests, their steps and their grades.

Metadata, as the pipeline sees it: kinds, outcomes, timings, tokens, cost and grades. A
person shows as a short tag from their id; the admin and people who accepted agreement v3
also show by name, with their requests in full (activity_details.py). The list can be cut
to one person, to one category (activity_category.py), or to one request looked up by
its id, whatever its age.
"""

import uuid
from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import ColumnElement, Float, cast, func, or_, select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.activity_category import CATEGORY_SCAN, category_of, everyone_shown
from ava.activity_details import shown_details, shown_people
from ava.budget import spent_this_month
from ava.metadata.tables import feedback, grades, requests, steps

TAG_LENGTH = 6  # "3f2a6c": tells requests apart without naming anyone
MILLISECONDS = 1000


@dataclass(frozen=True)
class ActivityQuery:
    since: datetime
    limit: int
    kind: str | None = None
    only_problems: bool = False  # failed, refused, or a grade that didn't pass
    user_id: uuid.UUID | None = None  # one person's requests only
    request_id: uuid.UUID | None = None  # one request, looked up by its id at any age
    category: str | None = None  # one category, among requests that may show in full

    @property
    def is_by_category(self) -> bool:
        return self.category is not None and self.request_id is None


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
        "spent_this_month_microusd": await spent_this_month(connection, datetime.now(UTC)),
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


def _rows_by_id(request_ids: list[uuid.UUID]) -> Any:
    return select(requests, _latency_ms().label("latency_ms")).where(
        requests.c.request_id.in_(request_ids)
    )


async def _request_rows(
    connection: AsyncConnection, query: ActivityQuery, only_people: set[uuid.UUID] | None = None
) -> list[Any]:
    if query.request_id is not None:
        return list((await connection.execute(_rows_by_id([query.request_id]))).mappings())
    conditions: list[ColumnElement[bool]] = [requests.c.started_at >= query.since]
    if only_people is not None:
        conditions.append(requests.c.user_id.in_(only_people))
    if query.user_id is not None:
        conditions.append(requests.c.user_id == query.user_id)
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


async def _linked_saves(
    connection: AsyncConnection, rows: list[Any], details: dict[uuid.UUID, dict[str, Any]]
) -> list[Any]:
    """The save requests of the drafts in `rows` that aren't listed: a looked-up draft
    brings its save along, so its whole story shows."""
    listed = {str(row["request_id"]) for row in rows}
    wanted: list[uuid.UUID] = []
    for row in rows:  # the listed drafts only: `details` may hold some the filter dropped
        saved_by = details.get(row["request_id"], {}).get("confirm_request_id")
        if saved_by and saved_by not in listed:
            wanted.append(uuid.UUID(saved_by))
    if not wanted:
        return []
    return list((await connection.execute(_rows_by_id(wanted))).mappings())


async def _found(
    connection: AsyncConnection, query: ActivityQuery, viewer: AdminViewer | None
) -> tuple[list[Any], dict[uuid.UUID, Any], dict[uuid.UUID, Any]]:
    """The listed requests, who among them shows by name, and the details that may show."""
    if viewer is None:  # metadata only: nothing to find a category in
        return ([] if query.is_by_category else await _request_rows(connection, query)), {}, {}
    if query.is_by_category:
        shown = await everyone_shown(connection, viewer.user_id)
        rows = await _request_rows(connection, replace(query, limit=CATEGORY_SCAN), shown)
    else:
        rows = await _request_rows(connection, query)
    user_ids = {row["user_id"] for row in rows if row["user_id"] is not None}
    people = await shown_people(connection, viewer.user_id, user_ids)
    details = await shown_details(connection, viewer.master_key, set(people), rows)
    if query.is_by_category:
        matching = [
            row for row in rows if category_of(details.get(row["request_id"], {})) == query.category
        ]
        rows = matching[: query.limit]
    return rows, people, details


async def recent(
    connection: AsyncConnection, query: ActivityQuery, viewer: AdminViewer | None = None
) -> list[dict[str, Any]]:
    rows, people, details = await _found(connection, query, viewer)
    if query.request_id is not None or query.is_by_category:
        rows += await _linked_saves(connection, rows, details)
    request_ids = [row["request_id"] for row in rows]
    step_rows = await _children(connection, steps, request_ids)
    grade_rows = await _children(connection, grades, request_ids)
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
            "person": people.get(row["user_id"]),  # name and id, only where it may show
            "for_business": row["business_id"] is not None,
            "steps": step_rows.get(row["request_id"], []),
            "grades": grade_rows.get(row["request_id"], []),
            "details": details.get(row["request_id"]),  # only where it may show (activity_details)
        }
        for row in rows
    ]
