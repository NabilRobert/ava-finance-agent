"""The web's bell (D142). The work is in ava/bell/.

GET  /v1/people/{user_id}/bell         the newest notices and announcements, and the unread
POST /v1/people/{user_id}/bell/seen    the panel was opened: marks read what it showed

Both work while plans are off: the bell is for everyone let in, and the launch announcement
goes out before the start day (D142). Notices about payments don't exist until then, so
nothing about plans shows early. A frozen person can still read the bell and clear
it (D102): marking read keeps nothing new, like a setting, so `seen` is a correction.
"""

import uuid
from datetime import UTC, datetime
from typing import Final

from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse
from pydantic import AwareDatetime, BaseModel

from ava.api.shared import CallerKey, plans_start_of, refusal_of, state_of
from ava.bell.announcement_rows import AnnouncementText, AnnouncementTexts
from ava.bell.kinds import NoticeKind, NoticeValue
from ava.bell.reading import BellAnnouncement, BellNotice, bell_of, mark_seen
from ava.bell.vocabulary import AnnouncementKind
from ava.people.shown_names import ShownName
from ava.request.gates import Admission

router = APIRouter(prefix="/v1/people/{user_id}/bell")
NO_CONTENT: Final = 204


class BellPayerResponse(BaseModel):
    """Who sent the proof an admin's notice is about, as the admin may see them."""

    tag: str
    yosan_username: str | None  # None before they accepted v11, or not chosen yet
    display_name: str | None  # Telegram's name; None when their agreement hides it, or none
    telegram_username: str | None  # None when hidden, or their Telegram has no @name


class BellNoticeResponse(BaseModel):
    """One of the person's own notices, mirrored in web/src/lib/bell.ts."""

    notice_id: uuid.UUID
    kind: NoticeKind
    values: dict[str, NoticeValue]  # the web words the kind from these (bell/kinds.py)
    created_at: datetime
    is_read: bool
    payer: BellPayerResponse | None  # proof_waiting only; None otherwise, or once they're gone


class AnnouncementTextResponse(BaseModel):
    title: str
    body: str


class AnnouncementTextsResponse(BaseModel):
    """Indonesian always; English and Japanese None when not written. The web picks one by
    the page's language, with the fallback of bell/vocabulary.py."""

    id: AnnouncementTextResponse
    en: AnnouncementTextResponse | None
    ja: AnnouncementTextResponse | None


class BellAnnouncementResponse(BaseModel):
    announcement_id: uuid.UUID
    kind: AnnouncementKind
    texts: AnnouncementTextsResponse
    published_at: datetime
    ends_at: datetime | None  # maintenance only
    is_read: bool


class BellResponse(BaseModel):
    notices: list[BellNoticeResponse]  # newest first
    announcements: list[BellAnnouncementResponse]  # newest first
    unread: int  # of all of both, also older ones than the lists show


class SeenBody(BaseModel):
    """The newest item's time as the panel showed it: newer ones stay unread."""

    up_to: AwareDatetime


def _payer_shown(payer: ShownName | None) -> BellPayerResponse | None:
    if payer is None:
        return None
    return BellPayerResponse(
        tag=payer.tag,
        yosan_username=payer.yosan_username,
        display_name=payer.display_name,
        telegram_username=payer.telegram_username,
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


def texts_shown(texts: AnnouncementTexts) -> AnnouncementTextsResponse:
    def one(text: AnnouncementText | None) -> AnnouncementTextResponse | None:
        if text is None:
            return None
        return AnnouncementTextResponse(title=text.title, body=text.body)

    return AnnouncementTextsResponse(
        id=AnnouncementTextResponse(title=texts.id.title, body=texts.id.body),
        en=one(texts.en),
        ja=one(texts.ja),
    )


def _announcement_shown(announcement: BellAnnouncement) -> BellAnnouncementResponse:
    return BellAnnouncementResponse(
        announcement_id=announcement.announcement_id,
        kind=announcement.kind,
        texts=texts_shown(announcement.texts),
        published_at=announcement.published_at,
        ends_at=announcement.ends_at,
        is_read=announcement.is_read,
    )


@router.get("", response_model=BellResponse)
async def bell(
    request: Request, user_id: uuid.UUID, caller_key: CallerKey = None
) -> BellResponse | JSONResponse:
    async with state_of(request).engine.begin() as connection:
        refusal = await refusal_of(
            connection,
            Admission(caller_key, None, user_id, None),
            "read",
            starts_on=plans_start_of(request),
        )
        if refusal is not None:
            return refusal
        shown = await bell_of(connection, user_id, datetime.now(UTC))
    return BellResponse(
        notices=[_notice_shown(notice) for notice in shown.notices],
        announcements=[_announcement_shown(item) for item in shown.announcements],
        unread=shown.unread,
    )


@router.post("/seen", status_code=NO_CONTENT, response_model=None)
async def seen(
    request: Request, user_id: uuid.UUID, body: SeenBody, caller_key: CallerKey = None
) -> Response:
    async with state_of(request).engine.begin() as connection:
        refusal = await refusal_of(
            connection,
            Admission(caller_key, None, user_id, None),
            "correct",
            starts_on=plans_start_of(request),
        )
        if refusal is not None:
            return refusal
        await mark_seen(connection, user_id, body.up_to, datetime.now(UTC))
    return Response(status_code=NO_CONTENT)
