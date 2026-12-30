"""The reports table (D98, migration 0060): bug reports and feature ideas people send.

Each row is one report from one person, with what the admin did about it. It sits outside
row-level security, as `approval_requests` does: only the admin reads reports, across
everyone, and a person's own routes only ever add one. Deleting the person deletes their
reports (the foreign key cascades), so every deletion path covers them.

A sign-in code report (D97, migration 0061) also keeps the admin's typed reason and the
keyed hash of the reported inbox, so rejecting it can lift that inbox's pause. Every
report has a unique reference (also 0061), the short code people quote. Its person
is the account the inbox was on when the email went: only an inbox on an account gets a
report link.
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
MAX_REASON_CHARS = 500  # what the admin types: a code report's reason (D97), a reply (D159)
KEYED_HASH_LENGTH = 64  # hex of an HMAC-SHA-256, as in account_tables.py
REFERENCE_LENGTH = 6  # "3F2A6C": short enough to read out (reports/reference.py)

reports = Table(
    "reports",
    metadata,
    Column("report_id", Uuid, primary_key=True),
    # How the person and the admin name it (D97), unique, drawn when it is filed.
    Column("reference", String(REFERENCE_LENGTH), nullable=False, unique=True),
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
    # The admin's own words: a code report's reason (D97) or the whole reply (D159); None on
    # a reply with fixed words only.
    Column("reason", String(MAX_REASON_CHARS), nullable=True),
    # The reported inbox's keyed hash, for lifting its pause; None unless kind is code.
    Column("address_hash", String(KEYED_HASH_LENGTH), nullable=True),
    CheckConstraint("kind IN ('bug', 'idea', 'code')", name="report_kind"),
    CheckConstraint("channel IN ('web', 'telegram', 'whatsapp', 'email')", name="report_channel"),
    CheckConstraint("(kind = 'code') = (address_hash IS NOT NULL)", name="report_code_inbox"),
    CheckConstraint("status IN ('new', 'seen', 'done')", name="report_status"),
    CheckConstraint("(status = 'done') = (closed_at IS NOT NULL)", name="report_closed"),
    Index("reports_newest", "sent_at"),
    Index("reports_person_day", "user_id", "sent_at"),
    Index("reports_closed", "closed_at"),
)
