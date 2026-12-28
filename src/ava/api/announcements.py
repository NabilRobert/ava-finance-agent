"""The admin's Pengumuman section (D142). The work is in ava/bell/.

GET    /v1/admin/announcements                     the newest, drafts and published
POST   /v1/admin/announcements                     a new draft
PUT    /v1/admin/announcements/{id}                change a draft
DELETE /v1/admin/announcements/{id}                delete a draft
GET    /v1/admin/announcements/{id}/preview        where it would go, and in which language
POST   /v1/admin/announcements/{id}/publish        send it out, as the preview showed it
POST   /v1/admin/announcements/{id}/take-down      out of the bell; unsent chats are dropped

Both keys, as on every admin route. Nothing reaches anyone before publish, which needs the
`updated_at` the preview showed. Refusals are {"reason": code} with a 404, 409 or 422. Each
action is logged by the announcement's id, never with its words.
"""

import logging
import uuid
from datetime import UTC, datetime
from typing import Final

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import JSONResponse

from ava.api.announcements_models import (
    AnnouncementBody,
    AnnouncementListResponse,
    AnnouncementResponse,
    NewAnnouncementBody,
    PreviewResponse,
    PublishBody,
    announcement_shown,
    preview_shown,
)
from ava.api.people import admin_only
from ava.api.shared import state_of
from ava.bell.announcement_rows import Announcement
from ava.bell.deliveries import ToldCounts, told_counts
from ava.bell.drafts import (
    AnnouncementProblemError,
    create_draft,
    delete_draft,
    newest_announcements,
    update_draft,
)
from ava.bell.publishing import preview_of, publish, take_down
from ava.payments.admin_filters import admins_day
from ava.plans.plan_on import plans_are_on

log = logging.getLogger(__name__)
router = APIRouter(prefix="/v1/admin/announcements", dependencies=[Depends(admin_only)])
NO_CONTENT: Final = 204
NOT_FOUND: Final = 404
CONFLICT: Final = 409
UNPROCESSABLE: Final = 422
STATUS_OF: Final[dict[str, int]] = {
    "not_found": NOT_FOUND,
    "ends_at_required": UNPROCESSABLE,
    "ends_at_not_allowed": UNPROCESSABLE,
    "ends_at_past": UNPROCESSABLE,
}  # every other reason is a 409: the announcement isn't in the state the action needs


def _refused(problem: AnnouncementProblemError) -> JSONResponse:
    status = STATUS_OF.get(problem.code, CONFLICT)
    return JSONResponse({"reason": problem.code}, status_code=status)


async def _shown(
    request: Request, announcement: Announcement, now: datetime
) -> AnnouncementResponse:
    async with state_of(request).engine.begin() as connection:
        counts = await told_counts(connection, [announcement.announcement_id])
    told = counts.get(announcement.announcement_id, ToldCounts())
    return announcement_shown(announcement, told, now)


@router.get("", response_model=AnnouncementListResponse)
async def announcements_list(request: Request) -> AnnouncementListResponse:
    now = datetime.now(UTC)
    async with state_of(request).engine.begin() as connection:
        newest = await newest_announcements(connection)
        counts = await told_counts(connection, [item.announcement_id for item in newest])
    items = [
        announcement_shown(item, counts.get(item.announcement_id, ToldCounts()), now)
        for item in newest
    ]
    return AnnouncementListResponse(items=items)


@router.post("", status_code=201, response_model=AnnouncementResponse)
async def new_announcement(
    request: Request, body: NewAnnouncementBody
) -> AnnouncementResponse | JSONResponse:
    now = datetime.now(UTC)
    try:
        async with state_of(request).engine.begin() as connection:
            draft = await create_draft(connection, body.choice(), body.admin_user_id, now)
    except AnnouncementProblemError as problem:
        return _refused(problem)
    log.info("the admin wrote announcement %s", draft.announcement_id)
    return await _shown(request, draft, now)


@router.put("/{announcement_id}", response_model=AnnouncementResponse)
async def change_announcement(
    request: Request, announcement_id: uuid.UUID, body: AnnouncementBody
) -> AnnouncementResponse | JSONResponse:
    now = datetime.now(UTC)
    try:
        async with state_of(request).engine.begin() as connection:
            draft = await update_draft(connection, announcement_id, body.choice(), now)
    except AnnouncementProblemError as problem:
        return _refused(problem)
    return await _shown(request, draft, now)


@router.delete("/{announcement_id}", status_code=NO_CONTENT, response_model=None)
async def remove_announcement(request: Request, announcement_id: uuid.UUID) -> Response:
    try:
        async with state_of(request).engine.begin() as connection:
            await delete_draft(connection, announcement_id)
    except AnnouncementProblemError as problem:
        return _refused(problem)
    log.info("the admin deleted draft announcement %s", announcement_id)
    return Response(status_code=NO_CONTENT)


@router.get("/{announcement_id}/preview", response_model=PreviewResponse)
async def announcement_preview(
    request: Request, announcement_id: uuid.UUID
) -> PreviewResponse | JSONResponse:
    now = datetime.now(UTC)
    try:
        async with state_of(request).engine.begin() as connection:
            preview = await preview_of(connection, announcement_id)
            counts = await told_counts(connection, [announcement_id])
    except AnnouncementProblemError as problem:
        return _refused(problem)
    return preview_shown(preview, counts.get(announcement_id, ToldCounts()), now)


@router.post("/{announcement_id}/publish", response_model=AnnouncementResponse)
async def publish_announcement(
    request: Request, announcement_id: uuid.UUID, body: PublishBody
) -> AnnouncementResponse | JSONResponse:
    now = datetime.now(UTC)
    is_plans_on = plans_are_on(state_of(request).payments.starts_on, admins_day(now))
    try:
        # One transaction: the published time and every delivery, or nothing (D142).
        async with state_of(request).engine.begin() as connection:
            published = await publish(
                connection, announcement_id, body.updated_at, now, is_plans_on
            )
    except AnnouncementProblemError as problem:
        return _refused(problem)
    log.info("the admin published announcement %s", announcement_id)
    return await _shown(request, published, now)


@router.post("/{announcement_id}/take-down", response_model=AnnouncementResponse)
async def take_down_announcement(
    request: Request, announcement_id: uuid.UUID
) -> AnnouncementResponse | JSONResponse:
    now = datetime.now(UTC)
    try:
        async with state_of(request).engine.begin() as connection:
            taken_down = await take_down(connection, announcement_id, now)
    except AnnouncementProblemError as problem:
        return _refused(problem)
    log.info("the admin took down announcement %s", announcement_id)
    return await _shown(request, taken_down, now)
