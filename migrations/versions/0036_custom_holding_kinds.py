"""People's own asset kinds (D61): one row per kind a person made, beside the fixed 11
(AS2), and the link from a holding to it.

A holding of a custom kind is stored as kind `other` with `custom_kind_id` set, so the
worth (D54) values it like any typed holding; the CHECK keeps the two in step. The kind's
side must match the holding's, which the code checks (src/ava/holding_kind_choice.py).
Deleting a kind moves its holdings first (src/ava/custom_holding_kinds.py), so the
foreign key takes no action of its own: a kind still in use can't be deleted. It is
checked at the end of the statement, so deleting the person, which cascades to both
tables at once, still works.

The table is a person's own, behind row-level security like holdings (0031), and it goes
when its user does. A name is unique per person whatever its case. Ask names a holding by
its kind's name, so a change to a kind raises the person's data version, as a change to a
holding does (0035): a cached answer can't keep an old name. Written by hand.

Revision ID: 0036
Revises: 0035
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0036"
down_revision: str | None = "0035"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SIDES = ("owned", "owed")
OWN_ROWS = "ava_scope_kind() = 'user' AND user_id = ava_scope_owner()"  # as 0031


def upgrade() -> None:
    op.create_table(
        "custom_holding_kinds",
        sa.Column("kind_id", sa.Uuid(), primary_key=True),
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("users.user_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=40), nullable=False),
        sa.Column(
            "side",
            sa.Enum(
                *SIDES,
                name="custom_holding_kind_side",
                native_enum=False,
                create_constraint=True,
                length=10,
            ),
            nullable=False,
        ),
        sa.Column("colour", sa.String(length=20), nullable=False),
        sa.Column("icon", sa.String(length=30), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.execute(
        "CREATE UNIQUE INDEX custom_holding_kinds_name "
        "ON custom_holding_kinds (user_id, lower(name))"
    )
    op.execute("ALTER TABLE custom_holding_kinds ENABLE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY owner_only ON custom_holding_kinds TO ava_app USING ({OWN_ROWS})")
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON custom_holding_kinds TO ava_app")
    op.execute(
        "CREATE TRIGGER custom_holding_kinds_bump_version "
        "AFTER INSERT OR UPDATE OR DELETE ON custom_holding_kinds "
        "FOR EACH ROW EXECUTE FUNCTION person_rows_changed()"
    )
    op.add_column(
        "holdings",
        sa.Column(
            "custom_kind_id",
            sa.Uuid(),
            sa.ForeignKey("custom_holding_kinds.kind_id", name="holdings_custom_kind"),
            nullable=True,
        ),
    )
    op.create_index("holdings_by_custom_kind", "holdings", ["custom_kind_id"])
    op.create_check_constraint(
        "holding_custom_kind_is_other", "holdings", "custom_kind_id IS NULL OR kind = 'other'"
    )


def downgrade() -> None:
    op.drop_constraint("holding_custom_kind_is_other", "holdings", type_="check")
    op.drop_index("holdings_by_custom_kind", "holdings")
    op.drop_column("holdings", "custom_kind_id")
    op.drop_table("custom_holding_kinds")
