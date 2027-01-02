"""A payment lowers the loan it was for (D162).

`loan_payments`: one row per spending entry that pays a loan, with the day and how much the loan
goes down. `is_counted` turns false while the entry is changed into something that pays no loan,
so changing it back brings the payment back. It belongs to one person, behind row-level security
as `holdings` is (0031), and it goes with its entry, its loan or its person (the foreign keys
cascade).

`entry_drafts.loan_ids`: the loans a draft's name fits, kept until the draft is saved.

Two triggers, as on `holding_amounts`: a payment makes cached answers old (0035) and the
person's Google Sheet due (0038). Both also fire when a cascade deletes the row.

Nothing is filled in: entries saved before this never lowered a loan, and still don't.

Down drops both, so loans read as last typed again. The entries stay.

Written by hand.

Revision ID: 0100
Revises: 0098
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0100"
down_revision: str | None = "0098"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OWN_ROWS = "ava_scope_kind() = 'user' AND user_id = ava_scope_owner()"  # as 0031
TRIGGERS = {
    "loan_payments_bump_version": "person_rows_changed",  # 0035
    "loan_payments_sheet_due": "sheet_rows_changed",  # 0038
}


def _cascading(column: str, parent: str, *, primary_key: bool = False) -> sa.Column[object]:
    return sa.Column(
        column,
        sa.Uuid(),
        sa.ForeignKey(parent, ondelete="CASCADE"),
        primary_key=primary_key,
        nullable=False,
    )


def upgrade() -> None:
    op.create_table(
        "loan_payments",
        _cascading("entry_id", "ledger_entries.entry_id", primary_key=True),
        _cascading("holding_id", "holdings.holding_id"),
        _cascading("user_id", "users.user_id"),
        sa.Column("on_day", sa.Date(), nullable=False),
        sa.Column("amount_minor", sa.BigInteger(), nullable=False),
        sa.Column("is_amount_chosen", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("is_counted", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("amount_minor > 0", name="loan_payment_is_positive"),
    )
    op.create_index("loan_payments_by_day", "loan_payments", ["holding_id", "on_day"])
    op.create_index("loan_payments_owner", "loan_payments", ["user_id"])
    op.execute("ALTER TABLE loan_payments ENABLE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY owner_only ON loan_payments TO ava_app USING ({OWN_ROWS})")
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON loan_payments TO ava_app")
    for trigger, function in TRIGGERS.items():
        op.execute(
            f"CREATE TRIGGER {trigger} AFTER INSERT OR UPDATE OR DELETE ON loan_payments "
            f"FOR EACH ROW EXECUTE FUNCTION {function}()"
        )
    op.add_column("entry_drafts", sa.Column("loan_ids", postgresql.JSONB(), nullable=True))


def downgrade() -> None:
    op.drop_column("entry_drafts", "loan_ids")
    op.drop_table("loan_payments")
