"""Ava's four metadata tables, and who may touch them.

Generated with alembic --autogenerate from src/ava/metadata/tables.py, then
the grants were added by hand.

Revision ID: 0001
Revises: none
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "deletions",
        sa.Column("deletion_id", sa.Uuid(), nullable=False),
        sa.Column(
            "owner_kind",
            sa.Enum(
                "user",
                "business",
                name="owner_kind",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=False,
        ),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("schema_version", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("deletion_id"),
    )
    op.create_index(
        "deletions_updated_at_key", "deletions", ["updated_at", "deletion_id"], unique=False
    )
    op.create_table(
        "requests",
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=True),
        sa.Column("business_id", sa.Uuid(), nullable=True),
        sa.Column(
            "kind",
            sa.Enum(
                "ask",
                "attach",
                name="request_kind",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=False,
        ),
        sa.Column(
            "document_type",
            sa.Enum(
                "receipt",
                "bill",
                "transfer_screenshot",
                name="document_type",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=True,
        ),
        sa.Column(
            "status",
            sa.Enum(
                "running",
                "succeeded",
                "failed",
                "refused",
                name="request_status",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=False,
        ),
        sa.Column(
            "refusal_reason",
            sa.Enum(
                "missing_key",
                "missing_transaction_fields",
                "unknown_user",
                "not_a_member",
                "file_too_large",
                "unsupported_file_type",
                "overloaded",
                name="refusal_reason",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=True,
        ),
        sa.Column("cache_hit", sa.Boolean(), nullable=True),
        sa.Column("trace_id", sa.String(length=32), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("schema_version", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "(status = 'refused') = (refusal_reason IS NOT NULL)", name="refusal_has_reason"
        ),
        sa.CheckConstraint(
            "kind = 'attach' OR document_type IS NULL", name="document_type_only_on_attach"
        ),
        sa.PrimaryKeyConstraint("request_id"),
    )
    op.create_index("requests_business_id", "requests", ["business_id"], unique=False)
    op.create_index(
        "requests_updated_at_key", "requests", ["updated_at", "request_id"], unique=False
    )
    op.create_index("requests_user_id", "requests", ["user_id"], unique=False)
    op.create_table(
        "feedback",
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column(
            "rating",
            sa.Enum(
                "up", "down", name="rating", native_enum=False, create_constraint=True, length=40
            ),
            nullable=False,
        ),
        sa.Column("schema_version", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["request_id"], ["requests.request_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("request_id"),
    )
    op.create_index(
        "feedback_updated_at_key", "feedback", ["updated_at", "request_id"], unique=False
    )
    op.create_table(
        "steps",
        sa.Column("step_id", sa.Uuid(), nullable=False),
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column("attempt", sa.Integer(), nullable=False),
        sa.Column(
            "step_kind",
            sa.Enum(
                "gate",
                "cache_lookup",
                "route",
                "find_entries",
                "search_help",
                "list_photos",
                "generate",
                "grounding_check",
                "check_file",
                "shrink",
                "encrypt",
                "store",
                name="step_kind",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.Enum(
                "succeeded",
                "failed",
                name="step_status",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=False,
        ),
        sa.Column(
            "error_type",
            sa.Enum(
                "timeout",
                "model_error",
                "tool_error",
                "database_error",
                "empty_retrieval",
                "ungrounded",
                "injection_blocked",
                name="error_type",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=True,
        ),
        sa.Column("latency_ms", sa.Integer(), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=False),
        sa.Column("output_tokens", sa.Integer(), nullable=False),
        sa.Column("model", sa.String(length=80), nullable=True),
        sa.Column("estimated_cost_microusd", sa.BigInteger(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("schema_version", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "(status = 'failed') = (error_type IS NOT NULL)", name="failure_has_error"
        ),
        sa.CheckConstraint("attempt >= 1", name="attempt_from_one"),
        sa.ForeignKeyConstraint(["request_id"], ["requests.request_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("step_id"),
    )
    op.create_index("steps_request_id", "steps", ["request_id"], unique=False)
    op.create_index("steps_updated_at_key", "steps", ["updated_at", "step_id"], unique=False)
    # The running Ava reads and writes its tables; the pipeline may only read them (N4).
    op.execute(
        "GRANT SELECT, INSERT, UPDATE, DELETE ON requests, steps, feedback, deletions TO ava_app"
    )
    op.execute("GRANT SELECT ON requests, steps, feedback, deletions TO ava_pipeline")


def downgrade() -> None:
    op.drop_index("steps_updated_at_key", table_name="steps")
    op.drop_index("steps_request_id", table_name="steps")
    op.drop_table("steps")
    op.drop_index("feedback_updated_at_key", table_name="feedback")
    op.drop_table("feedback")
    op.drop_index("requests_user_id", table_name="requests")
    op.drop_index("requests_updated_at_key", table_name="requests")
    op.drop_index("requests_business_id", table_name="requests")
    op.drop_table("requests")
    op.drop_index("deletions_updated_at_key", table_name="deletions")
    op.drop_table("deletions")
