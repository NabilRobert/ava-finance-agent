"""The fixed words of reports (D98): what a report is, where it came from, how far the admin
got with it, and the fixed replies the admin may send.

The words people read live in the i18n files (the bot's `lines_*.py`, WhatsApp's lines and
the web's `reports.ts`), keyed by these values, so nothing here is shown to anyone.
"""

from datetime import timedelta
from enum import StrEnum
from typing import Final


class ReportKind(StrEnum):
    """A bug report or a feature idea."""

    BUG = "bug"
    IDEA = "idea"


class ReportChannel(StrEnum):
    """Where the report was sent from."""

    WEB = "web"
    TELEGRAM = "telegram"
    WHATSAPP = "whatsapp"


class ReportStatus(StrEnum):
    """How far the admin got: not opened yet, read, or dealt with."""

    NEW = "new"
    SEEN = "seen"
    DONE = "done"


class ReplyKey(StrEnum):
    """One of the fixed replies (approved with D98). No free text: each has fixed words in
    every language, so nothing the admin types reaches a person."""

    FIXED = "fixed"
    ALREADY_KNOWN = "already_known"
    WORKS_AS_INTENDED = "works_as_intended"
    PLANNED = "planned"
    NOT_PLANNED = "not_planned"
    NEED_DETAIL = "need_detail"


# The replies that fit each kind: a bug isn't "planned", an idea isn't "fixed".
REPLIES_FOR: Final[dict[ReportKind, tuple[ReplyKey, ...]]] = {
    ReportKind.BUG: (
        ReplyKey.FIXED,
        ReplyKey.ALREADY_KNOWN,
        ReplyKey.WORKS_AS_INTENDED,
        ReplyKey.NEED_DETAIL,
    ),
    ReportKind.IDEA: (ReplyKey.PLANNED, ReplyKey.NOT_PLANNED, ReplyKey.NEED_DETAIL),
}

# A reply closes the report, except asking for more detail: the person may answer with a
# new report, so this one stays open as seen.
OPEN_AFTER_REPLY: Final = frozenset({ReplyKey.NEED_DETAIL})

REPORTS_PER_DAY: Final = 5  # settled with D98: plenty for a person, a wall for a script
DONE_RETENTION: Final = timedelta(days=90)  # agreement v8: deleted 90 days after it's dealt with
