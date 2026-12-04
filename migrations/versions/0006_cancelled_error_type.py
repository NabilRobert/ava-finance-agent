"""Allow the error type `cancelled`: work stopped before it finished.

The real runs left requests "running" for ever when the caller disconnected
mid-answer; they are now closed as failed with a `cancelled` step. Like 0002,
a new value means replacing the CHECK constraint; the schema version stays 1.

Revision ID: 0006
Revises: 0005
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ERROR_TYPES_BEFORE = (
    "timeout", "model_error", "tool_error", "database_error", "empty_retrieval",
    "ungrounded", "injection_blocked",
)  # fmt: skip
ERROR_TYPES_AFTER = (*ERROR_TYPES_BEFORE, "cancelled")


def _replace_check(error_types: tuple[str, ...]) -> None:
    allowed = ", ".join(f"'{error_type}'" for error_type in error_types)
    op.drop_constraint("error_type", "steps", type_="check")
    op.create_check_constraint("error_type", "steps", f"error_type IN ({allowed})")


def upgrade() -> None:
    _replace_check(ERROR_TYPES_AFTER)


def downgrade() -> None:
    _replace_check(ERROR_TYPES_BEFORE)
