"""What Ava did, for the admin's dashboard (D33): requests, their steps and their grades.

Metadata, as the pipeline sees it: kinds, outcomes, timings, tokens, cost and grades. A
person shows as a short tag from their id; the admin and people who accepted agreement v3
also show by name, with their requests in full (activity/details.py). The list can be cut
to one person, to one category (activity/category.py), or to one request looked up by
its id, whatever its age.
"""

import uuid
from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import UTC, datetime

from sqlalchemy import ColumnElement, Table, func, or_, select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.activity.category import CATEGORY_SCAN, category_of, everyone_shown
from ava.activity.details import (
    RequestRow,
    RequestSelect,
    latency_ms,
    listed_requests,
    shown_details,
    shown_people,
)
from ava.api.activity_models import (
    ActivitySummaryResponse,
    GradeRateResponse,
    GradeResponse,
    RequestActivityResponse,
    RequestCountResponse,
    RequestDetails,
    ShownPersonResponse,
    StepResponse,
    ThreadDetailsResponse,
)
from ava.limits.budget import spent_this_month
from ava.metadata.tables import feedback, grades, requests, steps

TAG_LENGTH = 6  # "3f2a6c": tells requests apart without naming anyone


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


async def _counts(connection: AsyncConnection, since: datetime) -> list[RequestCountResponse]:
    rows = await connection.execute(
        select(requests.c.kind, requests.c.status, func.count())
        .where(requests.c.started_at >= since)
        .group_by(requests.c.kind, requests.c.status)
    )
    return [
        RequestCountResponse(kind=kind, status=status, count=count) for kind, status, count in rows
    ]


async def _refusals(connection: AsyncConnection, since: datetime) -> dict[str, int]:
    rows = await connection.execute(
        select(requests.c.refusal_reason, func.count())
        .where(requests.c.started_at >= since, requests.c.refusal_reason.is_not(None))
        .group_by(requests.c.refusal_reason)
    )
    return {str(reason): count for reason, count in rows}


async def _grade_rates(connection: AsyncConnection, since: datetime) -> list[GradeRateResponse]:
    passed = func.count().filter(grades.c.passed)
    rows = await connection.execute(
        select(grades.c.grader, func.count(), passed, func.avg(grades.c.score))
        .join(requests, requests.c.request_id == grades.c.request_id)
        .where(requests.c.started_at >= since)
        .group_by(grades.c.grader)
    )
    return [
        GradeRateResponse(
            grader=grader,
            graded=total,
            passed=passed_count,
            average_score=None if average is None else round(float(average), 2),
        )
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


async def summary(connection: AsyncConnection, since: datetime) -> ActivitySummaryResponse:
    median = func.percentile_cont(0.5).within_group(latency_ms())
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
    return ActivitySummaryResponse(
        requests=await _counts(connection, since),
        refusals=await _refusals(connection, since),
        cost_microusd=int(cost or 0),
        spent_this_month_microusd=await spent_this_month(connection, datetime.now(UTC)),
        answer_median_ms=None if answer_median is None else round(answer_median),
        cache_hits=cache_hits,
        asks=asks,
        grades=await _grade_rates(connection, since),
        feedback=await _feedback(connection, since),
    )


def _problem() -> ColumnElement[bool]:
    failed_grade = (
        select(grades.c.request_id)
        .where(grades.c.request_id == requests.c.request_id, grades.c.passed.is_(False))
        .exists()
    )
    return or_(requests.c.status.in_(("failed", "refused")), failed_grade)


async def _request_rows_of(
    connection: AsyncConnection, statement: RequestSelect
) -> list[RequestRow]:
    return [RequestRow(*row) for row in await connection.execute(statement)]


def _rows_by_id(request_ids: list[uuid.UUID]) -> RequestSelect:
    return listed_requests().where(requests.c.request_id.in_(request_ids))


async def _request_rows(
    connection: AsyncConnection, query: ActivityQuery, only_people: set[uuid.UUID] | None = None
) -> list[RequestRow]:
    if query.request_id is not None:
        return await _request_rows_of(connection, _rows_by_id([query.request_id]))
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
        listed_requests()
        .where(*conditions)
        .order_by(requests.c.started_at.desc())
        .limit(query.limit)
    )
    return await _request_rows_of(connection, statement)


async def _children[Child: (StepResponse, GradeResponse)](
    connection: AsyncConnection, table: Table, child: type[Child], request_ids: list[uuid.UUID]
) -> dict[uuid.UUID, list[Child]]:
    """Each request's steps or grades, in the order they happened. The model leaves out the
    bookkeeping column `schema_version`, which isn't one of its fields."""
    rows = await connection.execute(
        select(table)
        .where(table.c.request_id.in_(request_ids))
        .order_by(table.c.updated_at if table is grades else table.c.started_at)
    )
    by_request: dict[uuid.UUID, list[Child]] = defaultdict(list)
    for row in rows.mappings():
        found = child.model_validate(dict(row))
        by_request[found.request_id].append(found)
    return by_request


def _tag(user_id: uuid.UUID | None) -> str | None:
    return None if user_id is None else user_id.hex[:TAG_LENGTH]


@dataclass(frozen=True)
class AdminViewer:
    """The admin looking: requests that may show in full do (activity/details.py)."""

    user_id: uuid.UUID
    master_key: bytes


async def _linked_saves(
    connection: AsyncConnection, rows: list[RequestRow], details: dict[uuid.UUID, RequestDetails]
) -> list[RequestRow]:
    """The save requests of the drafts in `rows` that aren't listed: a looked-up draft
    brings its save along, so its whole story shows."""
    listed = {row.request_id for row in rows}
    wanted: list[uuid.UUID] = []
    for row in rows:  # the listed drafts only: `details` may hold some the filter dropped
        found = details.get(row.request_id)
        saved_by = found.confirm_request_id if isinstance(found, ThreadDetailsResponse) else None
        if saved_by and saved_by not in listed:
            wanted.append(saved_by)
    if not wanted:
        return []
    return await _request_rows_of(connection, _rows_by_id(wanted))


type Found = tuple[
    list[RequestRow], dict[uuid.UUID, ShownPersonResponse], dict[uuid.UUID, RequestDetails]
]


async def _found(
    connection: AsyncConnection, query: ActivityQuery, viewer: AdminViewer | None
) -> Found:
    """The listed requests, who among them shows by name, and the details that may show."""
    if viewer is None:  # metadata only: nothing to find a category in
        return ([] if query.is_by_category else await _request_rows(connection, query)), {}, {}
    if query.is_by_category:
        shown = await everyone_shown(connection, viewer.user_id)
        rows = await _request_rows(connection, replace(query, limit=CATEGORY_SCAN), shown)
    else:
        rows = await _request_rows(connection, query)
    user_ids = {row.user_id for row in rows if row.user_id is not None}
    people = await shown_people(connection, viewer.user_id, user_ids)
    details = await shown_details(connection, viewer.master_key, set(people), rows)
    if query.is_by_category:
        matching = [
            row for row in rows if category_of(details.get(row.request_id)) == query.category
        ]
        rows = matching[: query.limit]
    return rows, people, details


async def recent(
    connection: AsyncConnection, query: ActivityQuery, viewer: AdminViewer | None = None
) -> list[RequestActivityResponse]:
    rows, people, details = await _found(connection, query, viewer)
    if query.request_id is not None or query.is_by_category:
        rows += await _linked_saves(connection, rows, details)
    request_ids = [row.request_id for row in rows]
    step_rows = await _children(connection, steps, StepResponse, request_ids)
    grade_rows = await _children(connection, grades, GradeResponse, request_ids)
    return [
        RequestActivityResponse(
            request_id=row.request_id,
            kind=row.kind,
            status=row.status,
            refusal_reason=row.refusal_reason,
            cache_hit=row.cache_hit,
            started_at=row.started_at,
            latency_ms=None if row.latency_ms is None else round(row.latency_ms),
            trace_id=row.trace_id,
            who=_tag(row.user_id),
            # Name and id, and the details, only where they may show (activity/details.py).
            person=people.get(row.user_id) if row.user_id else None,
            for_business=row.business_id is not None,
            steps=step_rows.get(row.request_id, []),
            grades=grade_rows.get(row.request_id, []),
            details=details.get(row.request_id),
        )
        for row in rows
    ]
