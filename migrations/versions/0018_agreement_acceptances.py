"""The user agreement (D35): who accepted which version, and the refusal `agreement_needed`.

agreement_acceptances keeps one row per person and version they accepted, with
where (bot or web) and when. People already in Ava get no rows: they accept on
their next message or visit. Written by hand.

Revision ID: 0018
Revises: 0017
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0018"
down_revision: str | None = "0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

REASONS_BEFORE = (
    "missing_key", "missing_transaction_fields", "unknown_user", "not_a_member",
    "file_too_large", "unsupported_file_type", "overloaded", "budget_exhausted",
    "awaiting_approval", "too_many_files",
)  # fmt: skip
REASONS_AFTER = (*REASONS_BEFORE, "agreement_needed")


def _replace_reasons(reasons: tuple[str, ...]) -> None:
    allowed = ", ".join(f"'{reason}'" for reason in reasons)
    op.drop_constraint("refusal_reason", "requests", type_="check")
    op.create_check_constraint("refusal_reason", "requests", f"refusal_reason IN ({allowed})")


def upgrade() -> None:
    op.create_table(
        "agreement_acceptances",
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("users.user_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column(
            "channel",
            sa.Enum(
                "bot",
                "web",
                name="agreement_channel",
                native_enum=False,
                create_constraint=True,
                length=10,
            ),
            nullable=False,
        ),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("user_id", "version"),
    )
    op.execute("GRANT SELECT, INSERT, DELETE ON agreement_acceptances TO ava_app")
    _replace_reasons(REASONS_AFTER)


def downgrade() -> None:
    _replace_reasons(REASONS_BEFORE)
    op.drop_table("agreement_acceptances")
