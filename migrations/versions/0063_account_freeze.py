"""The admin's Freeze (D102): pause using a person's data at their request, as agreement v8
promises ("ask the operator to pause using your data").

- `users` gains `frozen_at`, when the admin froze the account (None while it isn't frozen),
  and `frozen_reason`, the admin's own words for why, never shown to the person. Unfreezing
  clears both: no history is kept (D102). A reason never stays without a freeze. Nothing is
  backfilled; no one starts frozen.
- `requests` allows the refusal reason `frozen`, for whatever a frozen person sends that
  would record or ask. The vocabulary is text with a CHECK listing its values, so the new
  value replaces that constraint, as 0045 did.

Written by hand.

Revision ID: 0063
Revises: 0062
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0063"
down_revision: str | None = "0062"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

MAX_REASON_CHARS = 200  # as content/tables.py: FROZEN_REASON_MAX
REASONS_BEFORE = (
    "missing_key", "missing_transaction_fields", "unknown_user", "not_a_member",
    "file_too_large", "unsupported_file_type", "overloaded", "budget_exhausted",
    "awaiting_approval", "too_many_files", "agreement_needed", "rate_limited",
    "unsupported_language", "entry_not_found", "assets_off", "too_many_holdings",
    "daily_limit",
)  # fmt: skip
REASONS_AFTER = (*REASONS_BEFORE, "frozen")


def _replace_check(reasons: tuple[str, ...]) -> None:
    allowed = ", ".join(f"'{reason}'" for reason in reasons)
    op.drop_constraint("refusal_reason", "requests", type_="check")
    op.create_check_constraint("refusal_reason", "requests", f"refusal_reason IN ({allowed})")


def upgrade() -> None:
    op.add_column("users", sa.Column("frozen_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("users", sa.Column("frozen_reason", sa.String(MAX_REASON_CHARS), nullable=True))
    op.create_check_constraint(
        "users_frozen_reason_needs_freeze",
        "users",
        "frozen_reason IS NULL OR frozen_at IS NOT NULL",
    )
    _replace_check(REASONS_AFTER)


def downgrade() -> None:
    # Refusals kept as `frozen` can't stay under the older check: the reason goes back to
    # the nearest one it had, as a frozen account was refused for want of the gate's leave.
    op.execute(
        "UPDATE requests SET refusal_reason = 'awaiting_approval' WHERE refusal_reason = 'frozen'"
    )
    _replace_check(REASONS_BEFORE)
    op.drop_constraint("users_frozen_reason_needs_freeze", "users", type_="check")
    op.drop_column("users", "frozen_reason")
    op.drop_column("users", "frozen_at")
