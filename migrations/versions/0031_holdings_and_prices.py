"""Yosan v2's holdings and prices (D51-D54, slice A1): holdings, their dated amounts,
holding drafts, the opt-in record (feature_choices), the shared prices, and one metadata
row per price fetch.

The owner tables are a person's only, with row-level security as ledger_entries (0021):
Yosan's login sees a row only inside that person's scope. They cascade with their user,
so deleting a person deletes them. Prices are public, with no owner. The pipeline's login
reads only price_fetches, which says nothing about anyone. Written by hand.

Revision ID: 0031
Revises: 0030
"""

import uuid
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0031"
down_revision: str | None = "0030"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SIDES = ("owned", "owed")
KINDS = (
    "cash", "savings", "e_wallet", "foreign_currency", "gold", "silver", "property",
    "vehicle", "owed_to_me", "loan", "other",
)  # fmt: skip
SOURCES = ("frankfurter", "fawazahmed0", "goldprice_dev")
# A person's own rows only: holdings have no business column yet (D51).
OWN_ROWS = "ava_scope_kind() = 'user' AND user_id = ava_scope_owner()"
OWNER_TABLES = ("holdings", "holding_amounts", "holding_drafts", "feature_choices")


def _enum(values: Sequence[str], name: str, length: int = 20) -> sa.Enum:
    return sa.Enum(*values, name=name, native_enum=False, create_constraint=True, length=length)


def _owner() -> sa.Column[uuid.UUID]:
    return sa.Column(
        "user_id", sa.Uuid(), sa.ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False
    )


def _create_holdings() -> None:
    op.create_table(
        "holdings",
        sa.Column("holding_id", sa.Uuid(), primary_key=True),
        _owner(),
        sa.Column("side", _enum(SIDES, "holding_side", 10), nullable=False),
        sa.Column("kind", _enum(KINDS, "holding_kind"), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("unit", sa.String(3), nullable=False),
        sa.Column("purchase_price_minor", sa.BigInteger(), nullable=True),
        sa.Column("purchase_currency", sa.String(3), nullable=True),
        sa.Column("purchase_on", sa.Date(), nullable=True),
        sa.Column("yearly_rate_bps", sa.Integer(), nullable=True),
        sa.Column("added_on", sa.Date(), nullable=False),
        sa.Column("closed_on", sa.Date(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("yearly_rate_bps BETWEEN -5000 AND 5000", name="holding_rate_in_range"),
    )
    op.create_index("holdings_owner", "holdings", ["user_id"])
    op.create_table(
        "holding_amounts",
        sa.Column("amount_id", sa.Uuid(), primary_key=True),
        sa.Column(
            "holding_id",
            sa.Uuid(),
            sa.ForeignKey("holdings.holding_id", ondelete="CASCADE"),
            nullable=False,
        ),
        _owner(),
        sa.Column("on_day", sa.Date(), nullable=False),
        sa.Column("amount_minor", sa.BigInteger(), nullable=False),
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("edited_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("holding_amounts_by_day", "holding_amounts", ["holding_id", "on_day"])


def _create_drafts_and_choices() -> None:
    op.create_table(
        "holding_drafts",
        sa.Column("draft_id", sa.Uuid(), primary_key=True),
        sa.Column("request_id", sa.Uuid(), nullable=False),
        _owner(),
        sa.Column(
            "holding_id",
            sa.Uuid(),
            sa.ForeignKey("holdings.holding_id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("side", _enum(SIDES, "holding_draft_side", 10), nullable=False),
        sa.Column("kind", _enum(KINDS, "holding_draft_kind"), nullable=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("unit", sa.String(3), nullable=False),
        sa.Column("amount_minor", sa.BigInteger(), nullable=True),
        sa.Column("amount_choices", postgresql.JSONB(), nullable=True),
        sa.Column("on_day", sa.Date(), nullable=False),
        sa.Column("changes", postgresql.JSONB(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "feature_choices",
        sa.Column("choice_id", sa.Uuid(), primary_key=True),
        _owner(),
        sa.Column("feature", _enum(("assets",), "feature"), nullable=False),
        sa.Column("is_on", sa.Boolean(), nullable=False),
        sa.Column("notice_version", sa.Integer(), nullable=False),
        sa.Column("channel", _enum(("bot", "web"), "feature_channel", 10), nullable=False),
        sa.Column("chosen_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "feature_choices_latest", "feature_choices", ["user_id", "feature", "chosen_at"]
    )


def _create_prices() -> None:
    op.create_table(
        "prices",
        sa.Column("price_id", sa.Uuid(), primary_key=True),
        sa.Column("unit", sa.String(3), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("price", sa.Numeric(30, 12), nullable=False),
        sa.Column("source", _enum(SOURCES, "price_source"), nullable=False),
        sa.Column("rate_source", _enum(SOURCES, "price_rate_source"), nullable=True),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("prices_latest", "prices", ["unit", "currency", "fetched_at"])
    op.create_table(
        "price_fetches",
        sa.Column("fetch_id", sa.Uuid(), primary_key=True),
        sa.Column(
            "price_group", _enum(("currencies", "metals"), "price_group", 40), nullable=False
        ),
        sa.Column("source", _enum(SOURCES, "price_fetch_source", 40), nullable=True),
        sa.Column("used_backup", sa.Boolean(), nullable=False),
        sa.Column("worked", sa.Boolean(), nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("schema_version", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("price_fetches_latest", "price_fetches", ["price_group", "fetched_at"])


def _grant_and_secure() -> None:
    for table in OWNER_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY owner_only ON {table} TO ava_app USING ({OWN_ROWS})")
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON holdings, holding_amounts TO ava_app")
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON holding_drafts TO ava_app")
    op.execute("GRANT SELECT, INSERT ON feature_choices, prices, price_fetches TO ava_app")
    op.execute("GRANT SELECT ON price_fetches TO ava_pipeline")


def upgrade() -> None:
    _create_holdings()
    _create_drafts_and_choices()
    _create_prices()
    _grant_and_secure()


def downgrade() -> None:
    for table in ("price_fetches", "prices", "feature_choices", "holding_drafts"):
        op.drop_table(table)
    op.drop_table("holding_amounts")
    op.drop_table("holdings")
