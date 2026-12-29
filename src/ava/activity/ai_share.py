"""The share of questions answered without the AI, for "Yosan at work" (D150).

Counts only, never what was said. The groups and what puts a question in one are in
activity/ai_groups.py; this module reads them from the database for the page's window,
person and channel: the counts by group, how many drafts needed a model for their
category (a `categorise` step runs only when one was called, entries/categories.py), the
route of each listed question, and the filter that keeps only questions that used the AI.
The plan questions' line comes from its own counts (plan_question_share.py).
"""

import uuid
from collections import Counter
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import ColumnElement, Exists, and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.activity.ai_groups import MODEL_ROUTES, OUTSIDE_THE_SHARE, AiGroup, group_of
from ava.api.activity_models import AiGroupCountResponse, AiShareResponse, PlanQuestionsResponse
from ava.metadata.tables import request_channels, request_routes, requests, steps
from ava.metadata.vocabulary import ChatChannel, RequestKind, RequestStatus, Route, StepKind


@dataclass(frozen=True)
class ShareFilter:
    """The page's filters the share follows: its window, one person, one channel."""

    since: datetime
    user_id: uuid.UUID | None = None  # None: everyone
    channel: ChatChannel | None = None  # None: every channel


def _has_step(kind: StepKind) -> Exists:
    return (
        select(steps.c.request_id)
        .where(steps.c.request_id == requests.c.request_id, steps.c.step_kind == kind)
        .exists()
    )


def used_the_ai() -> ColumnElement[bool]:
    """A question a model wrote or tried to write, as ai_groups.group_of puts it in AI."""
    on_a_model_route = (
        select(request_routes.c.request_id)
        .where(
            request_routes.c.request_id == requests.c.request_id,
            request_routes.c.route.in_(MODEL_ROUTES),
        )
        .exists()
    )
    reached_the_model = or_(
        _has_step(StepKind.GENERATE), requests.c.status == RequestStatus.RUNNING
    )
    return and_(
        requests.c.kind == RequestKind.ASK,
        on_a_model_route,
        requests.c.cache_hit.is_not(True),
        reached_the_model,
    )


def _filtered(share_filter: ShareFilter, kind: RequestKind) -> list[ColumnElement[bool]]:
    conditions = [requests.c.kind == kind, requests.c.started_at >= share_filter.since]
    if share_filter.user_id is not None:
        conditions.append(requests.c.user_id == share_filter.user_id)
    if share_filter.channel is not None:
        conditions.append(request_channels.c.channel == share_filter.channel)
    return conditions


async def _group_counts(connection: AsyncConnection, share_filter: ShareFilter) -> Counter[AiGroup]:
    has_generate = _has_step(StepKind.GENERATE).label("has_generate")
    each = (
        select(request_routes.c.route, requests.c.cache_hit, requests.c.status, has_generate)
        .select_from(requests.outerjoin(request_routes).outerjoin(request_channels))
        .where(*_filtered(share_filter, RequestKind.ASK))
        .subquery()
    )
    rows = await connection.execute(
        select(
            each.c.route, each.c.cache_hit, each.c.status, each.c.has_generate, func.count()
        ).group_by(each.c.route, each.c.cache_hit, each.c.status, each.c.has_generate)
    )
    counts: Counter[AiGroup] = Counter()
    for route, cache_hit, status, has_generate_step, count in rows:
        counts[group_of(route, cache_hit, status, bool(has_generate_step))] += count
    return counts


async def _draft_counts(connection: AsyncConnection, share_filter: ShareFilter) -> tuple[int, int]:
    """How many drafts there were, and how many needed a model for their category."""
    with_ai = func.count().filter(_has_step(StepKind.CATEGORISE))
    row = await connection.execute(
        select(func.count(), with_ai)
        .select_from(requests.outerjoin(request_channels))
        .where(*_filtered(share_filter, RequestKind.DRAFT))
    )
    drafts, drafts_with_ai = row.one()
    return drafts, drafts_with_ai


async def ai_share(
    connection: AsyncConnection,
    share_filter: ShareFilter,
    plan_questions: PlanQuestionsResponse | None,
) -> AiShareResponse:
    """Every group's count in the window, zeros included, the drafts' line and the plan
    questions' line, which the route reads (plan_question_share.py imports admin_filters,
    which imports this module through activity/overview.py)."""
    counts = await _group_counts(connection, share_filter)
    drafts, drafts_with_ai = await _draft_counts(connection, share_filter)
    groups = [
        AiGroupCountResponse(
            group=group, count=counts[group], in_share=group not in OUTSIDE_THE_SHARE
        )
        for group in AiGroup
    ]
    return AiShareResponse(
        groups=groups,
        drafts=drafts,
        drafts_with_ai=drafts_with_ai,
        plan_questions=plan_questions,
    )


async def routes_of(
    connection: AsyncConnection, request_ids: list[uuid.UUID]
) -> dict[uuid.UUID, Route]:
    """The stored route of each of these requests that has one."""
    if not request_ids:
        return {}
    rows = await connection.execute(
        select(request_routes.c.request_id, request_routes.c.route).where(
            request_routes.c.request_id.in_(request_ids)
        )
    )
    return {request_id: route for request_id, route in rows}
