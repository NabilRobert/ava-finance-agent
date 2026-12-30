"""The JSON of the report routes (D98), mirrored as TypedDicts in `ava_client/reports.py`.

A person's own report is a bug or an idea from a chat or the web; a sign-in code report
(D97) comes only from the report page's own route (`api/code_reports.py`), so the person's
route refuses that kind and the email channel.
"""

import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, StringConstraints

from ava.content.report_tables import (
    MAX_NOTE_CHARS,
    MAX_PAGE_CHARS,
    MAX_REASON_CHARS,
    MAX_REPORT_CHARS,
)
from ava.reports.notices import ToldOn
from ava.reports.vocabulary import ReplyKey, ReportChannel, ReportKind, ReportStatus
from ava.request.fields import refuse_nul_or_invisible

# Each refuses a NUL and text made only of invisible characters (bugs 259, 260).
ReportText = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_REPORT_CHARS),
    AfterValidator(refuse_nul_or_invisible),
]
# A web path only: it starts with "/", and never carries a query or a fragment, which can
# hold a sign-in token.
WebPath = Annotated[
    str,
    StringConstraints(max_length=MAX_PAGE_CHARS, pattern=r"^/[^?#\s]*$"),
    AfterValidator(refuse_nul_or_invisible),
]
Note = Annotated[
    str, StringConstraints(max_length=MAX_NOTE_CHARS), AfterValidator(refuse_nul_or_invisible)
]
Reason = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_REASON_CHARS),
    AfterValidator(refuse_nul_or_invisible),
]
PersonReportKind = Literal[ReportKind.BUG, ReportKind.IDEA]
PersonReportChannel = Literal[ReportChannel.WEB, ReportChannel.TELEGRAM, ReportChannel.WHATSAPP]


class ReportBody(BaseModel):
    """One report as a channel sends it."""

    kind: PersonReportKind
    text: ReportText
    channel: PersonReportChannel
    page: WebPath | None = None  # None: sent from a chat


class ReportSentResponse(BaseModel):
    """The report kept."""

    report_id: uuid.UUID
    reference: str  # how the person and the admin name it, such as "3F2A6C"


class InboxReportResponse(BaseModel):
    """One report as the admin's inbox shows it."""

    report_id: uuid.UUID
    reference: str  # how the admin and the person name it, such as "3F2A6C"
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
    reason: str | None  # what the admin typed; None: fixed words only, or not answered yet
    told_on: ToldOn | None  # where a reply reaches the person; None: no chat connected
    replies: list[ReplyKey]  # the replies that fit its kind
    reasoned_replies: list[ReplyKey]  # those of them that need words the admin types


class InboxResponse(BaseModel):
    """The reports the filter picks, newest first, and the badge's count of new ones."""

    reports: list[InboxReportResponse]
    new_count: int


class ReportChangeBody(BaseModel):
    """The admin's status and note; one left out stays, and an empty note clears it."""

    status: ReportStatus | None = None
    note: Note | None = None


class ReplyBody(BaseModel):
    """The reply the admin picked, and the words they typed for one that takes any."""

    reply: ReplyKey
    reason: Reason | None = None  # None: a reply with fixed words only


class ReplySentResponse(BaseModel):
    """Who to tell, and in which words: the caller tells someone with Telegram, and
    WhatsApp's queue tells someone without (D89)."""

    user_id: uuid.UUID
    reference: str  # names the report in the person's message
    kind: ReportKind
    reply: ReplyKey
    reason: str | None  # None: a reply with fixed words only
    telegram_user_id: int | None  # None: no Telegram, so WhatsApp's queue tells them
    language: str | None  # None until they picked one
