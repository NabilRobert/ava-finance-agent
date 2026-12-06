"""Grades (D33): a row per check an Ava request passed or failed, and the `judge` step.

Fixed checks grade every answer and draft; a model judges a sample of answers. Only the
verdict is kept, never the text. Ava writes and reads grades; the pipeline may read them.
Written by hand.

Revision ID: 0014
Revises: 0013
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

STEP_KINDS_BEFORE = (
    "gate", "cache_lookup", "route", "find_entries", "search_help", "list_photos", "generate",
    "grounding_check", "check_file", "shrink", "encrypt", "store", "parse", "correct",
    "categorise",
)  # fmt: skip
STEP_KINDS_AFTER = (*STEP_KINDS_BEFORE, "judge")
GRADERS = (
    "grounded", "numbers_from_tools", "no_leak", "draft_kept", "category_kept", "judge",
)  # fmt: skip


def _replace_step_kinds(values: tuple[str, ...]) -> None:
    allowed = ", ".join(f"'{value}'" for value in values)
    op.drop_constraint("step_kind", "steps", type_="check")
    op.create_check_constraint("step_kind", "steps", f"step_kind IN ({allowed})")


def _vocabulary(values: tuple[str, ...], name: str) -> sa.Enum:
    return sa.Enum(*values, name=name, native_enum=False, create_constraint=True, length=40)


def upgrade() -> None:
    op.create_table(
        "grades",
        sa.Column("grade_id", sa.Uuid(), primary_key=True),
        sa.Column(
            "request_id",
            sa.Uuid(),
            sa.ForeignKey("requests.request_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("grader", _vocabulary(GRADERS, "grader"), nullable=False),
        sa.Column("graded_by", _vocabulary(("rule", "model"), "graded_by"), nullable=False),
        sa.Column("passed", sa.Boolean(), nullable=False),
        sa.Column("score", sa.Integer(), nullable=True),
        sa.Column("schema_version", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("score IS NULL OR score BETWEEN 1 AND 5", name="score_one_to_five"),
    )
    op.create_index("grades_request_id", "grades", ["request_id"])
    op.execute("GRANT SELECT, INSERT, DELETE ON grades TO ava_app")  # deleting an owner cascades
    op.execute("GRANT SELECT ON grades TO ava_pipeline")
    _replace_step_kinds(STEP_KINDS_AFTER)


def downgrade() -> None:
    _replace_step_kinds(STEP_KINDS_BEFORE)
    op.drop_table("grades")
