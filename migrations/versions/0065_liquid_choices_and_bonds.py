"""Liquid choices for every holding and fixed kind, and bonds as a fixed kind (D103).

A person can say a fixed kind is liquid or not (`kind_liquidity`, one row per kind they
changed; no row keeps Yosan's default), and can say it of one holding (`holdings.is_liquid`;
null follows its kind). `bonds` joins the fixed kinds, liquid by default. Nothing stored
changes: every holding counts as before until its owner flips a switch. The kinds are text
with a CHECK constraint listing the values, so a new value replaces that constraint, as
0045 did for a refusal reason. Written by hand.

Revision ID: 0065
Revises: 0064
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0065"
down_revision: str | None = "0064"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OWN_ROWS = "ava_scope_kind() = 'user' AND user_id = ava_scope_owner()"  # as 0031

KINDS_BEFORE = (
    "cash", "savings", "e_wallet", "foreign_currency", "gold", "silver", "property",
    "vehicle", "owed_to_me", "loan", "other",
)  # fmt: skip
KINDS_AFTER = (*KINDS_BEFORE, "bonds")
KIND_CHECKS = (("holdings", "holding_kind"), ("holding_drafts", "holding_draft_kind"))


def _kind_check(kinds: Sequence[str]) -> str:
    listed = ", ".join(f"'{kind}'" for kind in kinds)
    return f"kind IN ({listed})"


def _replace_kind_checks(kinds: Sequence[str]) -> None:
    for table, name in KIND_CHECKS:
        op.drop_constraint(name, table, type_="check")
        op.create_check_constraint(name, table, _kind_check(kinds))


def upgrade() -> None:
    _replace_kind_checks(KINDS_AFTER)
    op.add_column("holdings", sa.Column("is_liquid", sa.Boolean(), nullable=True))
    op.create_table(
        "kind_liquidity",
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("users.user_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("is_liquid", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("user_id", "kind"),
        sa.CheckConstraint(_kind_check(KINDS_AFTER), name="kind_liquidity_kind"),
    )
    # A switch flipped back and forth is an update; a holdings deletion removes the rows.
    # Each person sees only their own rows, as custom_holding_kinds (0036), and a change
    # raises their answer cache's version (0035) and makes their sheet due (0038), since
    # both show what is liquid.
    op.execute("ALTER TABLE kind_liquidity ENABLE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY owner_only ON kind_liquidity TO ava_app USING ({OWN_ROWS})")
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON kind_liquidity TO ava_app")
    op.execute(
        "CREATE TRIGGER kind_liquidity_bump_version "
        "AFTER INSERT OR UPDATE OR DELETE ON kind_liquidity "
        "FOR EACH ROW EXECUTE FUNCTION person_rows_changed()"
    )
    op.execute(
        "CREATE TRIGGER kind_liquidity_sheet_due "
        "AFTER INSERT OR UPDATE OR DELETE ON kind_liquidity "
        "FOR EACH ROW EXECUTE FUNCTION sheet_rows_changed()"
    )


def downgrade() -> None:
    op.drop_table("kind_liquidity")  # its policy and triggers go with it
    op.drop_column("holdings", "is_liquid")
    # Bonds go back to Lainnya, valued by hand as before; a draft's kind is asked again,
    # including one the person picked before ✅ (its saved changes), which 0064's code
    # would refuse to read.
    op.execute("UPDATE holdings SET kind = 'other' WHERE kind = 'bonds'")
    op.execute("UPDATE holding_drafts SET kind = NULL WHERE kind = 'bonds'")
    op.execute(
        "UPDATE holding_drafts SET changes = changes - 'kind' WHERE changes->>'kind' = 'bonds'"
    )
    _replace_kind_checks(KINDS_BEFORE)
