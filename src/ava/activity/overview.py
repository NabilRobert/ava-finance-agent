"""What Ava did, for the admin's dashboard (D33): requests, their steps and their grades.

Metadata, as the pipeline sees it: kinds, outcomes, timings, tokens, cost and grades. A
person shows as a short tag from their id; the admin and people who accepted agreement v3
also show by name, with their requests in full (activity/details.py). The list can be cut
to one person, to one category (activity/category.py), or to one request looked up by
its id, whatever its age. The run history (the Logs page, D101) reads the same list a
page at a time, back to the first request: each page starts where the last one ended.
"""

import uuid
from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import datetime

from sqlalchemy import ColumnElement, Table, or_, select, tuple_
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.activity.ai_groups import question_group
from ava.activity.ai_share import routes_of, used_the_ai
from ava.activity.category import CATEGORY_SCAN, category_of, everyone_shown
from ava.activity.details import (
    RequestRow,
    RequestSelect,
    listed_requests,
    shown_details,
    shown_people,
)
from ava.api.activity_models import (
    ActivityHistoryResponse,
    GradeResponse,
    RequestActivityResponse,
    RequestDetails,
    RunCursor,
    ShownPersonResponse,
    StepResponse,
    ThreadDetailsResponse,
)
from ava.metadata.tables import grades, request_channels, requests, steps
from ava.metadata.vocabulary import ChatChannel, Route

TAG_LENGTH = 6  # "3f2a6c": tells requests apart without naming anyone


@dataclass(frozen=True)
class ActivityQuery:
    since: datetime | None  # None: from the first request (the run history)
    limit: int
    kind: str | None = None
    only_problems: bool = False  # failed, refused, or a grade that didn't pass
    user_id: uuid.UUID | None = None  # one person's requests only
    request_id: uuid.UUID | None = None  # one request, looked up by its id at any age
    category: str | None = None  # one category, among requests that may show in full
    until: datetime | None = None  # started before this only; None: up to now
    before: RunCursor | None = None  # older than this request only; None: from the newest
    channel: ChatChannel | None = None  # one channel's requests only; None: every channel
    only_ai: bool = False  # questions a model wrote or tried to write (D150)

    @property
    def is_by_category(self) -> bool:
        return self.category is not None and self.request_id is None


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


def _span(query: ActivityQuery) -> list[ColumnElement[bool]]:
    """When the listed requests started: the window, and below the page before."""
    conditions: list[ColumnElement[bool]] = []
    if query.since is not None:
        conditions.append(requests.c.started_at >= query.since)
    if query.until is not None:
        conditions.append(requests.c.started_at < query.until)
    if query.before is not None:
        # A keyset, not an offset: rows that arrive meanwhile can't shift the pages, and
        # the index on (started_at, request_id) finds the place without counting rows.
        listed = tuple_(requests.c.started_at, requests.c.request_id)
        conditions.append(listed < tuple_(query.before.started_at, query.before.request_id))
    return conditions


async def _request_rows(
    connection: AsyncConnection, query: ActivityQuery, only_people: set[uuid.UUID] | None = None
) -> list[RequestRow]:
    if query.request_id is not None:
        return await _request_rows_of(connection, _rows_by_id([query.request_id]))
    conditions = _span(query)
    if only_people is not None:
        conditions.append(requests.c.user_id.in_(only_people))
    if query.user_id is not None:
        conditions.append(requests.c.user_id == query.user_id)
    if query.kind:
        conditions.append(requests.c.kind == query.kind)
    if query.channel is not None:
        conditions.append(request_channels.c.channel == query.channel)
    if query.only_problems:
        conditions.append(_problem())
    if query.only_ai:
        conditions.append(used_the_ai())
    statement = (
        listed_requests()
        .where(*conditions)
        .order_by(requests.c.started_at.desc(), requests.c.request_id.desc())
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


@dataclass(frozen=True)
class Found:
    """The listed requests, who among them shows by name, and the details that may show."""

    rows: list[RequestRow]
    people: dict[uuid.UUID, ShownPersonResponse]
    details: dict[uuid.UUID, RequestDetails]
    next_cursor: RunCursor | None  # None: nothing older to read


def _cursor_of(row: RequestRow) -> RunCursor:
    return RunCursor(started_at=row.started_at, request_id=row.request_id)


def next_cursor(
    scanned: list[RequestRow], scan_limit: int, matching: list[RequestRow], limit: int
) -> RunCursor | None:
    """Where the next page starts: after the last row listed when more matched than a page
    holds (a category), else after the last row read when the read was full. A read that
    came up short reached the oldest request: there is no next page."""
    if len(matching) > limit:
        return _cursor_of(matching[limit - 1])
    if len(scanned) == scan_limit:
        return _cursor_of(scanned[-1])
    return None


async def _found(
    connection: AsyncConnection, query: ActivityQuery, viewer: AdminViewer | None
) -> Found:
    """The listed requests, who among them shows by name, and the details that may show."""
    if query.request_id is not None:  # one request, whatever the rest of the filter says
        return await _shown(connection, viewer, await _request_rows(connection, query))
    if query.is_by_category:
        if viewer is None:  # metadata only: nothing to find a category in
            return Found([], {}, {}, None)
        return await _by_category(connection, query, viewer)
    scanned = await _request_rows(connection, query)
    found = await _shown(connection, viewer, scanned)
    return replace(found, next_cursor=next_cursor(scanned, query.limit, scanned, query.limit))


async def _by_category(
    connection: AsyncConnection, query: ActivityQuery, viewer: AdminViewer
) -> Found:
    """The requests that came to one category, among the next CATEGORY_SCAN that may show
    in full: a rare category fills a page slowly, so the cursor moves past what was read."""
    shown = await everyone_shown(connection, viewer.user_id)
    scanned = await _request_rows(connection, replace(query, limit=CATEGORY_SCAN), shown)
    found = await _shown(connection, viewer, scanned)
    matching = [
        row for row in scanned if category_of(found.details.get(row.request_id)) == query.category
    ]
    cursor = next_cursor(scanned, CATEGORY_SCAN, matching, query.limit)
    return replace(found, rows=matching[: query.limit], next_cursor=cursor)


async def _shown(
    connection: AsyncConnection, viewer: AdminViewer | None, rows: list[RequestRow]
) -> Found:
    """Who among `rows` shows by name, and the details that may show: none without a viewer."""
    if viewer is None:
        return Found(rows, {}, {}, None)
    user_ids = {row.user_id for row in rows if row.user_id is not None}
    people = await shown_people(connection, viewer.user_id, user_ids)
    details = await shown_details(connection, viewer.master_key, set(people), rows)
    return Found(rows, people, details, None)


def _response_of(
    row: RequestRow,
    found: Found,
    step_rows: dict[uuid.UUID, list[StepResponse]],
    grade_rows: dict[uuid.UUID, list[GradeResponse]],
    routes: dict[uuid.UUID, Route],
) -> RequestActivityResponse:
    request_steps = step_rows.get(row.request_id, [])
    step_kinds = [step.step_kind for step in request_steps]
    route = routes.get(row.request_id)
    return RequestActivityResponse(
        request_id=row.request_id,
        kind=row.kind,
        status=row.status,
        refusal_reason=row.refusal_reason,
        cache_hit=row.cache_hit,
        started_at=row.started_at,
        latency_ms=None if row.latency_ms is None else round(row.latency_ms),
        trace_id=row.trace_id,
        channel=row.channel,
        who=_tag(row.user_id),
        # Name and id, and the details, only where they may show (activity/details.py).
        person=found.people.get(row.user_id) if row.user_id else None,
        for_business=row.business_id is not None,
        steps=request_steps,
        grades=grade_rows.get(row.request_id, []),
        details=found.details.get(row.request_id),
        ai_group=question_group(row.kind, route, row.cache_hit, row.status, step_kinds),
    )


async def page_of(
    connection: AsyncConnection, query: ActivityQuery, viewer: AdminViewer | None = None
) -> ActivityHistoryResponse:
    """A page of requests with their steps and grades, and where the next page starts."""
    found = await _found(connection, query, viewer)
    rows = list(found.rows)
    if query.request_id is not None or query.is_by_category:
        rows += await _linked_saves(connection, rows, found.details)
    request_ids = [row.request_id for row in rows]
    step_rows = await _children(connection, steps, StepResponse, request_ids)
    grade_rows = await _children(connection, grades, GradeResponse, request_ids)
    routes = await routes_of(connection, request_ids)
    return ActivityHistoryResponse(
        requests=[_response_of(row, found, step_rows, grade_rows, routes) for row in rows],
        next_cursor=found.next_cursor,
    )


async def recent(
    connection: AsyncConnection, query: ActivityQuery, viewer: AdminViewer | None = None
) -> list[RequestActivityResponse]:
    """The window's latest requests, for Proses Yosan."""
    return (await page_of(connection, query, viewer)).requests
