"""Allow the refusal reason `entry_not_found`: a file attached to someone else's entry.

An attach names its entry by id. One that exists but isn't the caller's (another
person's, or a business's from personal scope) used to be accepted, and then its owner
could never delete it. It is now refused before anything is stored. The vocabulary is
text with a CHECK constraint listing the values, so a new value replaces that
constraint, as 0023 did. Written by hand.

Revision ID: 0026
Revises: 0025
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0026"
down_revision: str | None = "0025"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

REASONS_BEFORE = (
    "missing_key", "missing_transaction_fields", "unknown_user", "not_a_member",
    "file_too_large", "unsupported_file_type", "overloaded", "budget_exhausted",
    "awaiting_approval", "too_many_files", "agreement_needed", "rate_limited",
    "unsupported_language",
)  # fmt: skip
REASONS_AFTER = (*REASONS_BEFORE, "entry_not_found")


def _replace_check(reasons: tuple[str, ...]) -> None:
    allowed = ", ".join(f"'{reason}'" for reason in reasons)
    op.drop_constraint("refusal_reason", "requests", type_="check")
    op.create_check_constraint("refusal_reason", "requests", f"refusal_reason IN ({allowed})")


def upgrade() -> None:
    _replace_check(REASONS_AFTER)


def downgrade() -> None:
    _replace_check(REASONS_BEFORE)
