"""Plans (D129): the days a person's paid plan covers, the questions a model answered, and
the refusals the plans' limits give.

`paid_periods` holds one row per paid stretch, first and last day included, in the
person's own zone. Nothing is backfilled: no one has paid yet, and the people who joined
before plans start get their free month from `users.created_at`, with no row. A row goes
with its person (the foreign key cascades). It names a person but holds no entry, like
`agreement_acceptances`, so it has no row security. Ava's login only reads and adds rows
for now; the admin's payments (S3) are what add them.

`model_questions` holds a row per question given a place in the model's line, so the
plans count only what a model answers. Nothing is backfilled: counts begin with plans.

The refusal reasons `question_limit` and `receipt_limit`: the person's plan's AI questions
or receipts for the day or month are used; and `invites_off`, for a business made after
plans started (D131), listed so the vocabulary and the CHECK stay one list. The vocabulary
is text with a CHECK listing its values, so the new values replace that constraint, as 0071
did.

Written by hand.

Revision ID: 0078
Revises: 0077
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0078"
down_revision: str | None = "0077"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

REASONS_BEFORE = (
    "missing_key", "missing_transaction_fields", "unknown_user", "not_a_member",
    "file_too_large", "unsupported_file_type", "overloaded", "budget_exhausted",
    "awaiting_approval", "too_many_files", "agreement_needed", "rate_limited",
    "unsupported_language", "entry_not_found", "assets_off", "too_many_holdings",
    "daily_limit", "frozen", "provider_limit",
)  # fmt: skip
REASONS_AFTER = (*REASONS_BEFORE, "question_limit", "receipt_limit", "invites_off")


def _replace_check(reasons: tuple[str, ...]) -> None:
    allowed = ", ".join(f"'{reason}'" for reason in reasons)
    op.drop_constraint("refusal_reason", "requests", type_="check")
    op.create_check_constraint("refusal_reason", "requests", f"refusal_reason IN ({allowed})")


def upgrade() -> None:
    op.create_table(
        "paid_periods",
        sa.Column("period_id", sa.Uuid(), primary_key=True),
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("users.user_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "plan",
            sa.String(20),
            sa.CheckConstraint("plan IN ('gratis', 'pribadi')", name="paid_plan"),
            nullable=False,
        ),
        sa.Column("first_day", sa.Date(), nullable=False),
        sa.Column("last_day", sa.Date(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("first_day <= last_day", name="paid_period_days"),
    )
    op.create_index("paid_periods_person", "paid_periods", ["user_id", "last_day"])
    op.execute("GRANT SELECT, INSERT ON paid_periods TO ava_app")
    op.create_table(
        "model_questions",
        sa.Column("request_id", sa.Uuid(), primary_key=True),
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("users.user_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "business_id",
            sa.Uuid(),
            sa.ForeignKey("businesses.business_id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("asked_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("model_questions_person", "model_questions", ["user_id", "asked_at"])
    op.execute("GRANT SELECT, INSERT ON model_questions TO ava_app")
    _replace_check(REASONS_AFTER)


def downgrade() -> None:
    # The nearest older reason: the person's own limit for the day, "back tomorrow".
    op.execute(
        "UPDATE requests SET refusal_reason = 'daily_limit' "
        "WHERE refusal_reason IN ('question_limit', 'receipt_limit', 'invites_off')"
    )
    _replace_check(REASONS_BEFORE)
    op.drop_table("model_questions")
    op.drop_table("paid_periods")
