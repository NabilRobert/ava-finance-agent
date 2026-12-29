"""Ava's activity routes for the admin's dashboard (D33): what she did, never what was said,
except on the admin's own requests, which show in full for finding bugs (activity/details.py).

GET /v1/admin/activity           the window's summary, its share of questions answered
                                 without the AI (D150), its people, and its latest requests
                                 with their steps and grades; or one person's, one
                                 category's (among requests that may show in full), or one
                                 request by id
GET /v1/admin/activity/history   the same requests a page at a time, at any age, newest
                                 first (the Logs page, D101)

Both keys, as on every admin route (src/ava/api/people.py: admin_only).
"""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated, Self

from fastapi import APIRouter, Depends, Query, Request
from pydantic import AwareDatetime, BaseModel, Field, model_validator

from ava.activity.ai_share import ShareFilter, ai_share
from ava.activity.overview import ActivityQuery, AdminViewer, page_of, recent
from ava.activity.people import people_summary
from ava.activity.plan_question_share import plan_questions
from ava.activity.summary import summary
from ava.api.activity_models import ActivityHistoryResponse, ActivityResponse, RunCursor
from ava.api.people import admin_only
from ava.api.shared import AvaState, state_of
from ava.metadata.vocabulary import ChatChannel, RequestKind

MAX_HOURS = 24 * 7  # a week: the dashboard looks back, the history goes further
MAX_REQUESTS = 200
WINDOW_REQUESTS = 50  # the dashboard's window: the newest few, at a glance
HISTORY_PAGE = 50  # a page of the history: a screen or two, a quick read
MAX_CATEGORY_CHARS = 40  # the category columns' width (content/tables.py)

router = APIRouter(prefix="/v1/admin/activity", dependencies=[Depends(admin_only)])


class RunFilter(BaseModel):
    """What both routes filter by."""

    kind: RequestKind | None = None
    only_problems: bool = False
    only_ai: bool = False  # questions a model wrote or tried to write (D150)
    # The admin's own user id, from the web back end's session: their requests show in full.
    viewer_user_id: uuid.UUID | None = None
    user_id: uuid.UUID | None = None  # one person's requests
    request_id: uuid.UUID | None = None  # one request, looked up by its id at any age
    category: str | None = Field(default=None, max_length=MAX_CATEGORY_CHARS)
    channel: ChatChannel | None = None  # one channel's requests; None: every channel


class ActivityFilter(RunFilter):
    hours: int = Field(default=24, ge=1, le=MAX_HOURS)
    limit: int = Field(default=WINDOW_REQUESTS, ge=1, le=MAX_REQUESTS)


class HistoryFilter(RunFilter):
    limit: int = Field(default=HISTORY_PAGE, ge=1, le=MAX_REQUESTS)
    since: AwareDatetime | None = None  # started at or after; None: from the first
    until: AwareDatetime | None = None  # started before; None: up to now
    # The page before's last request (its next_cursor); both or neither. None: the newest.
    before_at: AwareDatetime | None = None
    before_id: uuid.UUID | None = None

    @model_validator(mode="after")
    def has_whole_cursor(self) -> Self:
        if (self.before_at is None) != (self.before_id is None):
            raise ValueError("before_at and before_id come together: pass both, or neither")
        return self

    def cursor(self) -> RunCursor | None:
        if self.before_at is None or self.before_id is None:
            return None
        return RunCursor(started_at=self.before_at, request_id=self.before_id)


def _viewer(state: AvaState, run_filter: RunFilter) -> AdminViewer | None:
    if run_filter.viewer_user_id is None:
        return None
    return AdminViewer(run_filter.viewer_user_id, state.keys.master_key)


@router.get("", response_model=ActivityResponse)
async def activity(
    request: Request, activity_filter: Annotated[ActivityFilter, Query()]
) -> ActivityResponse:
    state = state_of(request)
    since = datetime.now(UTC) - timedelta(hours=activity_filter.hours)
    query = ActivityQuery(
        since,
        activity_filter.limit,
        activity_filter.kind.value if activity_filter.kind else None,
        activity_filter.only_problems,
        activity_filter.user_id,
        activity_filter.request_id,
        activity_filter.category,
        channel=activity_filter.channel,
        only_ai=activity_filter.only_ai,
    )
    share_filter = ShareFilter(since, activity_filter.user_id, activity_filter.channel)
    async with state.engine.connect() as connection:
        return ActivityResponse(
            since=since,
            monthly_budget_usd=state.services.monthly_budget_usd,
            summary=await summary(connection, since),
            ai_share=await ai_share(
                connection, share_filter, await plan_questions(connection, share_filter)
            ),
            people=await people_summary(connection, since, activity_filter.viewer_user_id),
            requests=await recent(connection, query, _viewer(state, activity_filter)),
        )


@router.get("/history", response_model=ActivityHistoryResponse)
async def history(
    request: Request, history_filter: Annotated[HistoryFilter, Query()]
) -> ActivityHistoryResponse:
    """A page of requests at any age, with no summary or people: those count a window."""
    state = state_of(request)
    query = ActivityQuery(
        history_filter.since,
        history_filter.limit,
        history_filter.kind.value if history_filter.kind else None,
        history_filter.only_problems,
        history_filter.user_id,
        history_filter.request_id,
        history_filter.category,
        until=history_filter.until,
        before=history_filter.cursor(),
        channel=history_filter.channel,
        only_ai=history_filter.only_ai,
    )
    async with state.engine.connect() as connection:
        return await page_of(connection, query, _viewer(state, history_filter))
