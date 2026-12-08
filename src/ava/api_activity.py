"""Ava's activity route for the admin's dashboard (D33): what she did, never what was said,
except on the admin's own requests, which show in full for finding bugs (activity_details.py).

GET /v1/admin/activity   the window's summary and its latest requests, with their steps
                         and grades

Both keys, as on every admin route (src/ava/api_people.py: admin_only).
"""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field

from ava.activity import ActivityQuery, AdminViewer, recent, summary
from ava.api_people import admin_only
from ava.api_shared import state_of
from ava.metadata.vocabulary import RequestKind

MAX_HOURS = 24 * 7  # a week: the dashboard looks back, the warehouse keeps history
MAX_REQUESTS = 200

router = APIRouter(prefix="/v1/admin/activity", dependencies=[Depends(admin_only)])


class ActivityFilter(BaseModel):
    hours: int = Field(default=24, ge=1, le=MAX_HOURS)
    limit: int = Field(default=50, ge=1, le=MAX_REQUESTS)
    kind: RequestKind | None = None
    only_problems: bool = False
    # The admin's own user id, from the web back end's session: their requests show in full.
    viewer_user_id: uuid.UUID | None = None


@router.get("")
async def activity(
    request: Request, activity_filter: Annotated[ActivityFilter, Query()]
) -> dict[str, Any]:
    state = state_of(request)
    since = datetime.now(UTC) - timedelta(hours=activity_filter.hours)
    query = ActivityQuery(
        since,
        activity_filter.limit,
        activity_filter.kind.value if activity_filter.kind else None,
        activity_filter.only_problems,
    )
    viewer = None
    if activity_filter.viewer_user_id is not None:
        viewer = AdminViewer(activity_filter.viewer_user_id, state.keys.master_key)
    async with state.engine.connect() as connection:
        return {
            "since": since,
            "spend_cap_usd": state.services.spend_cap_usd,
            "summary": await summary(connection, since),
            "requests": await recent(connection, query, viewer),
        }
