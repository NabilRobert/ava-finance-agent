"""Allow the refusal reason `unsupported_language`: a question Yosan won't answer (D41).

Yosan answers in English, Indonesian and Japanese only; a question in another language
is refused before the model runs. The vocabulary is stored as text with a CHECK
constraint listing the values, so a new value means replacing that constraint, as
0020 did. Written by hand.

Revision ID: 0023
Revises: 0021
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0023"
down_revision: str | None = "0021"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

REASONS_BEFORE = (
    "missing_key", "missing_transaction_fields", "unknown_user", "not_a_member",
    "file_too_large", "unsupported_file_type", "overloaded", "budget_exhausted",
    "awaiting_approval", "too_many_files", "agreement_needed", "rate_limited",
)  # fmt: skip
REASONS_AFTER = (*REASONS_BEFORE, "unsupported_language")


def _replace_check(reasons: tuple[str, ...]) -> None:
    allowed = ", ".join(f"'{reason}'" for reason in reasons)
    op.drop_constraint("refusal_reason", "requests", type_="check")
    op.create_check_constraint("refusal_reason", "requests", f"refusal_reason IN ({allowed})")


def upgrade() -> None:
    _replace_check(REASONS_AFTER)


def downgrade() -> None:
    _replace_check(REASONS_BEFORE)
