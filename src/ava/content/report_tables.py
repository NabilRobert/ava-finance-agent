"""The reports table (D98, migration 0060): bug reports and feature ideas people send.

Each row is one report from one person, with what the admin did about it. It sits outside
row-level security, as `approval_requests` does: only the admin reads reports, across
everyone, and a person's own routes only ever add one. Deleting the person deletes their
reports (the foreign key cascades), so every deletion path covers them.
"""

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    String,
    Table,
    Uuid,
    false,
)

from ava.database.schema import metadata

MAX_REPORT_CHARS = 2000  # settled with the feature (D98): enough for steps, not an essay
MAX_NOTE_CHARS = 1000  # the admin's own note: a line or two of reminders
MAX_PAGE_CHARS = 200  # a web path such as /assets; never its query
MAX_VERSION_CHARS = 40  # a commit id, or "dev"

reports = Table(
    "reports",
    metadata,
    Column("report_id", Uuid, primary_key=True),
    Column("user_id", Uuid, ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False),
    Column("kind", String(8), nullable=False),
    Column("text", String(MAX_REPORT_CHARS), nullable=False),
    Column("channel", String(16), nullable=False),
    Column("page", String(MAX_PAGE_CHARS), nullable=True),  # None: sent from a chat
    Column("app_version", String(MAX_VERSION_CHARS), nullable=False),
    Column("sent_at", DateTime(timezone=True), nullable=False),
    Column("status", String(8), nullable=False, server_default="new"),
    Column("closed_at", DateTime(timezone=True), nullable=True),  # None: not done
    Column("note", String(MAX_NOTE_CHARS), nullable=True),  # None: the admin wrote none
    Column("reply", String(24), nullable=True),  # None: not answered yet
    Column("replied_at", DateTime(timezone=True), nullable=True),  # None: not answered yet
    # Owed to someone whose only chat is WhatsApp: told with their next reply (D89).
    Column("whatsapp_due", Boolean, nullable=False, server_default=false()),
    CheckConstraint("kind IN ('bug', 'idea')", name="report_kind"),
    CheckConstraint("channel IN ('web', 'telegram', 'whatsapp')", name="report_channel"),
    CheckConstraint("status IN ('new', 'seen', 'done')", name="report_status"),
    CheckConstraint("(status = 'done') = (closed_at IS NOT NULL)", name="report_closed"),
    Index("reports_newest", "sent_at"),
    Index("reports_person_day", "user_id", "sent_at"),
    Index("reports_closed", "closed_at"),
)
