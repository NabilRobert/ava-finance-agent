"""The web's bell (D142). The work is in ava/bell/.

GET  /v1/people/{user_id}/bell         the newest items and how many are unread
POST /v1/people/{user_id}/bell/seen    the panel was opened: marks read what it showed

Both 404 while plans are off on the person's day, as the bell is part of the subscription's
launch and the web shows none until then. A frozen person can still read the bell and clear
it (D102): marking read keeps nothing new, like a setting, so `seen` is a correction.
"""

import uuid
from datetime import UTC, datetime
from typing import Final

from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse
from pydantic import AwareDatetime, BaseModel

from ava.api.payments import require_plans_on
from ava.api.shared import CallerKey, refusal_of, state_of
from ava.bell.kinds import NoticeKind, NoticeValue
from ava.bell.payers import Payer
from ava.bell.reading import BellNotice, bell_of, mark_seen
from ava.request.gates import Admission

router = APIRouter(prefix="/v1/people/{user_id}/bell")
NO_CONTENT: Final = 204


class BellPayerResponse(BaseModel):
    """Who sent the proof an admin's notice is about, as the admin may see them."""

    tag: str
    display_name: str | None  # None when their agreement hides it, or they have none
    username: str | None  # None when hidden, or their Telegram has no @name


class BellNoticeResponse(BaseModel):
    """One of the person's own notices, mirrored in web/src/lib/bell.ts."""

    notice_id: uuid.UUID
    kind: NoticeKind
    values: dict[str, NoticeValue]  # the web words the kind from these (bell/kinds.py)
    created_at: datetime
    is_read: bool
    payer: BellPayerResponse | None  # proof_waiting only; None otherwise, or once they're gone


class BellResponse(BaseModel):
    notices: list[BellNoticeResponse]  # newest first
    unread: int  # of all their notices, also older ones than the list shows


class SeenBody(BaseModel):
    """The newest item's time as the panel showed it: newer ones stay unread."""

    up_to: AwareDatetime


def _payer_shown(payer: Payer | None) -> BellPayerResponse | None:
    if payer is None:
        return None
    return BellPayerResponse(
        tag=payer.tag, display_name=payer.display_name, username=payer.username
    )


def _notice_shown(notice: BellNotice) -> BellNoticeResponse:
    return BellNoticeResponse(
        notice_id=notice.notice_id,
        kind=notice.kind,
        values=notice.values,
        created_at=notice.created_at,
        is_read=notice.is_read,
        payer=_payer_shown(notice.payer),
    )


@router.get("", response_model=BellResponse)
async def bell(
    request: Request, user_id: uuid.UUID, caller_key: CallerKey = None
) -> BellResponse | JSONResponse:
    async with state_of(request).engine.begin() as connection:
        await require_plans_on(request, connection, user_id)
        refusal = await refusal_of(connection, Admission(caller_key, None, user_id, None), "read")
        if refusal is not None:
            return refusal
        shown = await bell_of(connection, user_id)
    return BellResponse(
        notices=[_notice_shown(notice) for notice in shown.notices], unread=shown.unread
    )


@router.post("/seen", status_code=NO_CONTENT, response_model=None)
async def seen(
    request: Request, user_id: uuid.UUID, body: SeenBody, caller_key: CallerKey = None
) -> Response:
    async with state_of(request).engine.begin() as connection:
        await require_plans_on(request, connection, user_id)
        refusal = await refusal_of(connection, Admission(caller_key, None, user_id, None), "correct")
        if refusal is not None:
            return refusal
        await mark_seen(connection, user_id, body.up_to, datetime.now(UTC))
    return Response(status_code=NO_CONTENT)
