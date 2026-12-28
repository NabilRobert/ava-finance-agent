"""A person's own notices for the web's bell (D142).

`person_notices` holds one row per notice: its kind and the values its words are filled
with, never a finished sentence, so the web says it in the reader's language. A partial
unique index keeps a caller's `once_key` once per person, so a retried job or a restart adds
nothing twice. Rows go with their person (the foreign key cascades). They name a person but
hold no entry, like `payment_requests`, so they have no row security. `bell_marks` keeps how
far each person has seen the bell, one row per person, also gone with them.

`announcements` holds what the admin writes to everyone, a draft until published;
`announcement_deliveries` one row per person a big or maintenance one goes to in chat, so a
restart sends nobody twice. A delivery goes with its person and its announcement.

The downgrade drops the table.

Written by hand.

Revision ID: 0081
Revises: 0079
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0081"
# 0080 (plan reminders) isn't on the branch yet: whichever of the two lands later points its
# down_revision at the other, so the branch keeps one head.
down_revision: str | None = "0079"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "person_notices",
        sa.Column("notice_id", sa.Uuid(), primary_key=True),
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("users.user_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("kind", sa.String(40), nullable=False),
        sa.Column("notice_values", JSONB(), nullable=False),
        sa.Column("once_key", sa.String(120), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("person_notices_newest", "person_notices", ["user_id", "created_at"])
    op.create_index(
        "person_notices_once",
        "person_notices",
        ["user_id", "once_key"],
        unique=True,
        postgresql_where=sa.text("once_key IS NOT NULL"),
    )
    op.create_table(
        "bell_marks",
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("users.user_id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("seen_through", sa.DateTime(timezone=True), nullable=False),
    )
    _create_announcements()
    op.execute("GRANT SELECT, INSERT, UPDATE ON person_notices, bell_marks TO ava_app")
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON announcements TO ava_app")
    op.execute("GRANT SELECT, INSERT, UPDATE ON announcement_deliveries TO ava_app")


def _create_announcements() -> None:
    op.create_table(
        "announcements",
        sa.Column("announcement_id", sa.Uuid(), primary_key=True),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("title_id", sa.String(80), nullable=False),
        sa.Column("body_id", sa.String(600), nullable=False),
        sa.Column("title_en", sa.String(80), nullable=True),
        sa.Column("body_en", sa.String(600), nullable=True),
        sa.Column("title_ja", sa.String(80), nullable=True),
        sa.Column("body_ja", sa.String(600), nullable=True),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_by",
            sa.Uuid(),
            sa.ForeignKey("users.user_id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("taken_down_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("kind IN ('small', 'big', 'maintenance')", name="announcement_kind"),
        sa.CheckConstraint("(title_en IS NULL) = (body_en IS NULL)", name="announcement_en_whole"),
        sa.CheckConstraint("(title_ja IS NULL) = (body_ja IS NULL)", name="announcement_ja_whole"),
        sa.CheckConstraint(
            "(kind = 'maintenance') = (ends_at IS NOT NULL)",
            name="announcement_maintenance_ends",
        ),
    )
    op.create_index("announcements_newest", "announcements", ["created_at"])
    op.create_table(
        "announcement_deliveries",
        sa.Column(
            "announcement_id",
            sa.Uuid(),
            sa.ForeignKey("announcements.announcement_id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("users.user_id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("channel", sa.String(10), nullable=False),
        sa.Column("queued_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("told_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("outcome", sa.String(10), nullable=True),
        sa.CheckConstraint("channel IN ('telegram', 'whatsapp')", name="delivery_channel"),
        sa.CheckConstraint("outcome IN ('sent', 'gone')", name="delivery_outcome"),
        sa.CheckConstraint("(told_at IS NULL) = (outcome IS NULL)", name="delivery_told_whole"),
    )
    op.create_index(
        "announcement_deliveries_waiting",
        "announcement_deliveries",
        ["channel", "user_id"],
        postgresql_where=sa.text("told_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_table("announcement_deliveries")
    op.drop_table("announcements")
    op.drop_table("bell_marks")
    op.drop_table("person_notices")
