"""The window's numbers for the admin's dashboard (D33): requests by kind and outcome,
refusals, cost, the answer cache, grader pass rates and feedback. Counts only, never
what was said; activity/overview.py lists the requests themselves.
"""

from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.activity.details import latency_ms
from ava.api.activity_models import (
    ActivitySummaryResponse,
    GradeRateResponse,
    RequestCountResponse,
)
from ava.limits.budget import spent_this_month
from ava.metadata.tables import feedback, grades, requests, steps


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
