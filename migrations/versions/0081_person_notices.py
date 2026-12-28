"""A person's own notices for the web's bell (D142).

`person_notices` holds one row per notice: its kind and the values its words are filled
with, never a finished sentence, so the web says it in the reader's language. A partial
unique index keeps a caller's `once_key` once per person, so a retried job or a restart adds
nothing twice. Rows go with their person (the foreign key cascades). They name a person but
hold no entry, like `payment_requests`, so they have no row security. `bell_marks` keeps how
far each person has seen the bell, one row per person, also gone with them.

Yosan's announcements join this migration in a later commit, before it is released.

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
    op.execute("GRANT SELECT, INSERT, UPDATE ON person_notices, bell_marks TO ava_app")


def downgrade() -> None:
    op.drop_table("bell_marks")
    op.drop_table("person_notices")
