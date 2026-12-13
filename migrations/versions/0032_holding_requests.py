"""Allow Yosan v2's holding requests and their refusals (D51, D55, slice A2): the request
kinds `holding_draft` and `holding_confirm`, and the refusal reasons `assets_off` (assets
switched off) and `too_many_holdings` (past 100). Each vocabulary is text with a CHECK
constraint listing its values, so a new value replaces that constraint, as 0026 did.
Written by hand.

Revision ID: 0032
Revises: 0031
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0032"
down_revision: str | None = "0031"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

KINDS_BEFORE = ("ask", "attach", "draft", "confirm")
KINDS_AFTER = (*KINDS_BEFORE, "holding_draft", "holding_confirm")
REASONS_BEFORE = (
    "missing_key", "missing_transaction_fields", "unknown_user", "not_a_member",
    "file_too_large", "unsupported_file_type", "overloaded", "budget_exhausted",
    "awaiting_approval", "too_many_files", "agreement_needed", "rate_limited",
    "unsupported_language", "entry_not_found",
)  # fmt: skip
REASONS_AFTER = (*REASONS_BEFORE, "assets_off", "too_many_holdings")


def _replace_check(name: str, column: str, values: tuple[str, ...]) -> None:
    allowed = ", ".join(f"'{value}'" for value in values)
    op.drop_constraint(name, "requests", type_="check")
    op.create_check_constraint(name, "requests", f"{column} IN ({allowed})")


def upgrade() -> None:
    _replace_check("request_kind", "kind", KINDS_AFTER)
    _replace_check("refusal_reason", "refusal_reason", REASONS_AFTER)


def downgrade() -> None:
    _replace_check("request_kind", "kind", KINDS_BEFORE)
    _replace_check("refusal_reason", "refusal_reason", REASONS_BEFORE)
