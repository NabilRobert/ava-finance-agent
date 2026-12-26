"""The refusal reason `provider_limit` (D115): the model provider refused a question for spend
or credit, so Ask answered with its own line instead of the usual "try again later". Kept as
a refusal, it doesn't count against the person's questions for today (D66). The vocabulary
is text with a CHECK listing its values, so the new value replaces that constraint, as 0063
did.

Written by hand.

Revision ID: 0071
Revises: 0070
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0071"
down_revision: str | None = "0070"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

REASONS_BEFORE = (
    "missing_key", "missing_transaction_fields", "unknown_user", "not_a_member",
    "file_too_large", "unsupported_file_type", "overloaded", "budget_exhausted",
    "awaiting_approval", "too_many_files", "agreement_needed", "rate_limited",
    "unsupported_language", "entry_not_found", "assets_off", "too_many_holdings",
    "daily_limit", "frozen",
)  # fmt: skip
REASONS_AFTER = (*REASONS_BEFORE, "provider_limit")


def _replace_check(reasons: tuple[str, ...]) -> None:
    allowed = ", ".join(f"'{reason}'" for reason in reasons)
    op.drop_constraint("refusal_reason", "requests", type_="check")
    op.create_check_constraint("refusal_reason", "requests", f"refusal_reason IN ({allowed})")


def upgrade() -> None:
    _replace_check(REASONS_AFTER)


def downgrade() -> None:
    # The nearest older reason: the shared model budget ran out, which also wasn't the
    # person's doing and didn't count.
    op.execute(
        "UPDATE requests SET refusal_reason = 'budget_exhausted' "
        "WHERE refusal_reason = 'provider_limit'"
    )
    _replace_check(REASONS_BEFORE)
