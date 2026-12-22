"""Reports and ideas people send, for the admin's inbox (D98).

One row per report: bug or idea, the text, the channel, the web page (web only), the app
version and the time, then the admin's status, note and fixed reply. Outside row-level
security, like `approval_requests`: only the admin reads them. Ava's login adds and updates
them; the owner's login (`ava purge`) deletes a done one 90 days after it closed, and
deleting a person deletes theirs (the foreign key cascades).

0060 follows 0059 (the sign-in code report, D97) once that lands; until then it follows
0058, so this branch has one head.

Written by hand.

Revision ID: 0060
Revises: 0058
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0060"
down_revision: str | None = "0058"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "reports",
        sa.Column("report_id", sa.Uuid(), primary_key=True),
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("users.user_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("kind", sa.String(8), nullable=False),
        sa.Column("text", sa.String(2000), nullable=False),
        sa.Column("channel", sa.String(16), nullable=False),
        sa.Column("page", sa.String(200), nullable=True),
        sa.Column("app_version", sa.String(40), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(8), nullable=False, server_default="new"),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("note", sa.String(1000), nullable=True),
        sa.Column("reply", sa.String(24), nullable=True),
        sa.Column("replied_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("whatsapp_due", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.CheckConstraint("kind IN ('bug', 'idea')", name="report_kind"),
        sa.CheckConstraint("channel IN ('web', 'telegram', 'whatsapp')", name="report_channel"),
        sa.CheckConstraint("status IN ('new', 'seen', 'done')", name="report_status"),
        sa.CheckConstraint("(status = 'done') = (closed_at IS NOT NULL)", name="report_closed"),
    )
    op.create_index("reports_newest", "reports", ["sent_at"])
    op.create_index("reports_person_day", "reports", ["user_id", "sent_at"])
    op.create_index("reports_closed", "reports", ["closed_at"])
    op.execute("GRANT SELECT, INSERT, UPDATE ON reports TO ava_app")


def downgrade() -> None:
    op.drop_table("reports")
