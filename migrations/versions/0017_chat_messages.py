"""The Ask conversation (D37): one row per exchange in a person's thread, sealed.

Content only: the pipeline's login gets nothing here. Written by hand.

Numbered 0017 after names (0015) and the user agreement (0016). The agreement is still on
its own branch, so this follows 0015 for now; whichever merges second re-points its
down_revision at the other.

Revision ID: 0017
Revises: 0015
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0017"
down_revision: str | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _vocabulary(values: tuple[str, ...], name: str) -> sa.Enum:
    return sa.Enum(*values, name=name, native_enum=False, create_constraint=True, length=20)


def upgrade() -> None:
    op.create_table(
        "chat_messages",
        sa.Column("message_id", sa.Uuid(), primary_key=True),
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("users.user_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "business_id",
            sa.Uuid(),
            sa.ForeignKey("businesses.business_id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("kind", _vocabulary(("question", "entry", "topic"), "chat_kind"), nullable=False),
        sa.Column("channel", _vocabulary(("telegram", "web"), "chat_channel"), nullable=False),
        sa.Column("sealed_body", sa.LargeBinary(), nullable=True),
        sa.Column("request_id", sa.Uuid(), nullable=True, unique=True),
        sa.Column("draft_id", sa.Uuid(), nullable=True),
        sa.Column(
            "outcome",
            _vocabulary(("pending", "saved", "discarded"), "draft_outcome"),
            nullable=True,
        ),
        sa.Column(
            "entry_id",
            sa.Uuid(),
            sa.ForeignKey("ledger_entries.entry_id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "chat_messages_thread", "chat_messages", ["user_id", "business_id", "created_at"]
    )
    op.create_index("chat_messages_draft", "chat_messages", ["draft_id"])
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON chat_messages TO ava_app")


def downgrade() -> None:
    op.drop_table("chat_messages")
