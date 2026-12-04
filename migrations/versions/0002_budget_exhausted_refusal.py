"""Allow the refusal reason `budget_exhausted`: the spending cap (N1, D15).

The vocabulary is stored as text with a CHECK constraint listing the values,
so a new value means replacing that constraint. Rows keep their shape, so the
schema version stays 1.

Revision ID: 0002
Revises: 0001
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

REASONS_BEFORE = (
    "missing_key", "missing_transaction_fields", "unknown_user", "not_a_member",
    "file_too_large", "unsupported_file_type", "overloaded",
)  # fmt: skip
REASONS_AFTER = (*REASONS_BEFORE, "budget_exhausted")


def _replace_check(reasons: tuple[str, ...]) -> None:
    allowed = ", ".join(f"'{reason}'" for reason in reasons)
    op.drop_constraint("refusal_reason", "requests", type_="check")
    op.create_check_constraint("refusal_reason", "requests", f"refusal_reason IN ({allowed})")


def upgrade() -> None:
    _replace_check(REASONS_AFTER)


def downgrade() -> None:
    _replace_check(REASONS_BEFORE)
