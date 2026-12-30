"""The fixed words of reports (D98): what a report is, where it came from, how far the admin
got with it, and the replies the admin may send. A person reads the admin's own words in two
places: as the whole reply to a problem or an idea (CUSTOM, D159), and as the reason under
the decision on a sign-in code they reported from the code email (D97).

The words people read live in the i18n files (the bot's `lines_*.py`, WhatsApp's lines and
the web's `reports.ts`), keyed by these values, so nothing here is shown to anyone.
"""

from datetime import timedelta
from enum import StrEnum
from typing import Final


class ReportKind(StrEnum):
    """A bug report, a feature idea, or a sign-in code the inbox's owner didn't ask for (D97)."""

    BUG = "bug"
    IDEA = "idea"
    CODE = "code"


class ReportChannel(StrEnum):
    """Where the report was sent from."""

    WEB = "web"
    TELEGRAM = "telegram"
    WHATSAPP = "whatsapp"
    EMAIL = "email"  # the "Report it" link in a sign-in code email (D97)


class ReportStatus(StrEnum):
    """How far the admin got: not opened yet, read, or dealt with."""

    NEW = "new"
    SEEN = "seen"
    DONE = "done"


class ReplyKey(StrEnum):
    """How the admin answers. All but CUSTOM have fixed words in every language (approved with
    D98); the ones in REASONED_REPLIES also carry what the admin typed."""

    FIXED = "fixed"
    ALREADY_KNOWN = "already_known"
    WORKS_AS_INTENDED = "works_as_intended"
    PLANNED = "planned"
    NOT_PLANNED = "not_planned"
    NEED_DETAIL = "need_detail"
    APPROVED = "approved"  # a code report: the pause stays for its day
    REJECTED = "rejected"  # a code report: the pause is lifted now
    CUSTOM = "custom"  # the admin's own words are the whole reply (D159)


# The replies that fit each kind: a bug isn't "planned", an idea isn't "fixed".
REPLIES_FOR: Final[dict[ReportKind, tuple[ReplyKey, ...]]] = {
    ReportKind.BUG: (
        ReplyKey.FIXED,
        ReplyKey.ALREADY_KNOWN,
        ReplyKey.WORKS_AS_INTENDED,
        ReplyKey.NEED_DETAIL,
        ReplyKey.CUSTOM,
    ),
    ReportKind.IDEA: (
        ReplyKey.PLANNED,
        ReplyKey.NOT_PLANNED,
        ReplyKey.NEED_DETAIL,
        ReplyKey.CUSTOM,
    ),
    ReportKind.CODE: (ReplyKey.APPROVED, ReplyKey.REJECTED),
}

# The replies that need words the admin types, which the person reads as written: a code
# report's reason (D97), or the whole reply (D159). Kept in `reports.reason`.
REASONED_REPLIES: Final = frozenset({ReplyKey.APPROVED, ReplyKey.REJECTED, ReplyKey.CUSTOM})

# A reply closes the report, except asking for more detail: the person may answer with a
# new report, so this one stays open as seen.
OPEN_AFTER_REPLY: Final = frozenset({ReplyKey.NEED_DETAIL})

REPORTS_PER_DAY: Final = 5  # settled with D98: plenty for a person, a wall for a script
DONE_RETENTION: Final = timedelta(days=90)  # agreement v8: deleted 90 days after it's dealt with
