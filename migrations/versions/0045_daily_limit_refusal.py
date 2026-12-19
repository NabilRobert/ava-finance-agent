"""Allow the refusal reason `daily_limit`: past a person's 30 questions today (D66).

The daily question limit is counted from the requests table, so a restart or a deploy no
longer hands everyone a fresh 30. Its own reason, rather than `rate_limited`, lets the
person be told "back tomorrow" instead of "wait a few minutes". The vocabulary is text with
a CHECK constraint listing the values, so a new value replaces that constraint, as 0032 did.
Written by hand.

Revision ID: 0045
Revises: 0044
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0045"
down_revision: str | None = "0044"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

REASONS_BEFORE = (
    "missing_key", "missing_transaction_fields", "unknown_user", "not_a_member",
    "file_too_large", "unsupported_file_type", "overloaded", "budget_exhausted",
    "awaiting_approval", "too_many_files", "agreement_needed", "rate_limited",
    "unsupported_language", "entry_not_found", "assets_off", "too_many_holdings",
)  # fmt: skip
REASONS_AFTER = (*REASONS_BEFORE, "daily_limit")


def _replace_check(reasons: tuple[str, ...]) -> None:
    allowed = ", ".join(f"'{reason}'" for reason in reasons)
    op.drop_constraint("refusal_reason", "requests", type_="check")
    op.create_check_constraint("refusal_reason", "requests", f"refusal_reason IN ({allowed})")


def upgrade() -> None:
    _replace_check(REASONS_AFTER)


def downgrade() -> None:
    _replace_check(REASONS_BEFORE)
