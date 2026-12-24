"""Ava's activity route for the admin's dashboard (D33): what she did, never what was said,
except on the admin's own requests, which show in full for finding bugs (activity/details.py).

GET /v1/admin/activity   the window's summary, its people, and its latest requests with
                         their steps and grades; or one person's, one category's
                         (among requests that may show in full), or one request by id

Both keys, as on every admin route (src/ava/api/people.py: admin_only).
"""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field

from ava.activity.overview import ActivityQuery, AdminViewer, recent
from ava.activity.people import people_summary
from ava.activity.summary import summary
from ava.api.activity_models import ActivityResponse
from ava.api.people import admin_only
from ava.api.shared import state_of
from ava.metadata.vocabulary import RequestKind

MAX_HOURS = 24 * 7  # a week: the dashboard looks back, the warehouse keeps history
MAX_REQUESTS = 200
MAX_CATEGORY_CHARS = 40  # the category columns' width (content/tables.py)

router = APIRouter(prefix="/v1/admin/activity", dependencies=[Depends(admin_only)])


class ActivityFilter(BaseModel):
    hours: int = Field(default=24, ge=1, le=MAX_HOURS)
    limit: int = Field(default=50, ge=1, le=MAX_REQUESTS)
    kind: RequestKind | None = None
    only_problems: bool = False
    # The admin's own user id, from the web back end's session: their requests show in full.
    viewer_user_id: uuid.UUID | None = None
    user_id: uuid.UUID | None = None  # one person's requests
    request_id: uuid.UUID | None = None  # one request, looked up by its id at any age
    category: str | None = Field(default=None, max_length=MAX_CATEGORY_CHARS)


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
    )
    viewer = None
    if activity_filter.viewer_user_id is not None:
        viewer = AdminViewer(activity_filter.viewer_user_id, state.keys.master_key)
    async with state.engine.connect() as connection:
        return ActivityResponse(
            since=since,
            monthly_budget_usd=state.services.monthly_budget_usd,
            summary=await summary(connection, since),
            people=await people_summary(connection, since, activity_filter.viewer_user_id),
            requests=await recent(connection, query, viewer),
        )
