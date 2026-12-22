"""The JSON of the report routes (D98), mirrored as TypedDicts in `ava_client/reports.py`."""

import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, StringConstraints

from ava.content.report_tables import MAX_NOTE_CHARS, MAX_PAGE_CHARS, MAX_REPORT_CHARS
from ava.reports.vocabulary import ReplyKey, ReportChannel, ReportKind, ReportStatus

ReportText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_REPORT_CHARS)
]
# A web path only: it starts with "/", and never carries a query or a fragment, which can
# hold a sign-in token.
WebPath = Annotated[str, StringConstraints(max_length=MAX_PAGE_CHARS, pattern=r"^/[^?#\s]*$")]
Note = Annotated[str, StringConstraints(max_length=MAX_NOTE_CHARS)]


class ReportBody(BaseModel):
    """One report as a channel sends it."""

    kind: ReportKind
    text: ReportText
    channel: ReportChannel
    page: WebPath | None = None  # None: sent from a chat


class ReportSentResponse(BaseModel):
    """The report kept."""

    report_id: uuid.UUID


class InboxReportResponse(BaseModel):
    """One report as the admin's inbox shows it."""

    report_id: uuid.UUID
    user_id: uuid.UUID
    kind: ReportKind
    text: str
    channel: ReportChannel
    page: str | None  # None: sent from a chat
    app_version: str
    sent_at: datetime
    status: ReportStatus
    closed_at: datetime | None  # None: not done
    note: str | None  # None: the admin wrote none
    reply: ReplyKey | None  # None: not answered yet
    replied_at: datetime | None  # None: not answered yet
    replies: list[ReplyKey]  # the fixed replies that fit its kind


class InboxResponse(BaseModel):
    """The reports the filter picks, newest first, and the badge's count of new ones."""

    reports: list[InboxReportResponse]
    new_count: int


class ReportChangeBody(BaseModel):
    """The admin's status and note; one left out stays, and an empty note clears it."""

    status: ReportStatus | None = None
    note: Note | None = None


class ReplyBody(BaseModel):
    """The fixed reply the admin picked."""

    reply: ReplyKey


class ReplySentResponse(BaseModel):
    """Who to tell, and in which words: the caller tells someone with Telegram, and
    WhatsApp's queue tells someone without (D89)."""

    user_id: uuid.UUID
    kind: ReportKind
    reply: ReplyKey
    telegram_user_id: int | None  # None: no Telegram, so WhatsApp's queue tells them
    language: str | None  # None until they picked one
