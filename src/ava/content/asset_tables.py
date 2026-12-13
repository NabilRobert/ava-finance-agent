"""Yosan v2's holdings and prices (D51-D54, migration 0031): what a person owns and owes,
its dated amounts, drafts waiting for ✅, the opt-in record, and the shared prices.

The owner tables are a person's only (no business column until businesses get assets),
behind row-level security like ledger_entries, and they go when their user does (the
foreign keys cascade), so "delete my data" removes them. `prices` is public data with no
owner. Net worth is never stored: src/ava/worth.py works it out when read (D54).
"""

from enum import StrEnum

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Table,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB

from ava.metadata.vocabulary import AgreementChannel, Feature, HoldingKind, HoldingSide, PriceSource
from ava.schema import metadata, stored_values

MAX_YEARLY_RATE_BPS = 5000  # the person's own rate: -50% to +50% a year (AS21, AS26)
PRICE_DIGITS = 12  # decimal places kept on a price per unit: exact enough for any listed unit


def _choice(enum_class: type[StrEnum], name: str, length: int = 20) -> Enum:
    return Enum(
        enum_class,
        name=name,
        native_enum=False,
        create_constraint=True,
        length=length,
        values_callable=stored_values,
    )


def _owner() -> Column[object]:
    return Column("user_id", Uuid, ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False)


holdings = Table(
    "holdings",
    metadata,
    Column("holding_id", Uuid, primary_key=True),
    _owner(),
    Column("side", _choice(HoldingSide, "holding_side", 10), nullable=False),
    Column("kind", _choice(HoldingKind, "holding_kind"), nullable=False),
    Column("name", String(200), nullable=False),
    # A listed currency, or XAU or XAG (src/ava/asset_units.py).
    Column("unit", String(3), nullable=False),
    Column("purchase_price_minor", BigInteger, nullable=True),
    Column("purchase_currency", String(3), nullable=True),
    Column("purchase_on", Date, nullable=True),
    Column("yearly_rate_bps", Integer, nullable=True),
    Column("added_on", Date, nullable=False),  # the history starts here (AS13)
    Column("closed_on", Date, nullable=True),  # sold or paid off (AS8)
    Column("created_at", DateTime(timezone=True), nullable=False),
    CheckConstraint(
        f"yearly_rate_bps BETWEEN -{MAX_YEARLY_RATE_BPS} AND {MAX_YEARLY_RATE_BPS}",
        name="holding_rate_in_range",
    ),
)
Index("holdings_owner", holdings.c.user_id)

# Never overwritten by an update, which adds a dated row (AS6); a mistake can be edited or
# deleted. A priced holding's amount is its quantity, a typed one's its value.
holding_amounts = Table(
    "holding_amounts",
    metadata,
    Column("amount_id", Uuid, primary_key=True),
    Column(
        "holding_id",
        Uuid,
        ForeignKey("holdings.holding_id", ondelete="CASCADE"),
        nullable=False,
    ),
    _owner(),
    Column("on_day", Date, nullable=False),
    Column("amount_minor", BigInteger, nullable=False),
    Column("request_id", Uuid, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("edited_at", DateTime(timezone=True), nullable=True),
)
Index("holding_amounts_by_day", holding_amounts.c.holding_id, holding_amounts.c.on_day)

holding_drafts = Table(
    "holding_drafts",
    metadata,
    Column("draft_id", Uuid, primary_key=True),
    Column("request_id", Uuid, nullable=False),
    _owner(),
    # Set when the draft updates an existing holding (D55).
    Column(
        "holding_id", Uuid, ForeignKey("holdings.holding_id", ondelete="CASCADE"), nullable=True
    ),
    Column("side", _choice(HoldingSide, "holding_draft_side", 10), nullable=False),
    # None while the person still picks it from buttons (AS7).
    Column("kind", _choice(HoldingKind, "holding_draft_kind"), nullable=True),
    Column("name", String(200), nullable=False),
    Column("unit", String(3), nullable=False),
    Column("amount_minor", BigInteger, nullable=True),
    Column("amount_choices", JSONB, nullable=True),
    Column("on_day", Date, nullable=False),
    Column("changes", JSONB, nullable=True),  # the person's changes before ✅, as entry_drafts
    Column("created_at", DateTime(timezone=True), nullable=False),
)

# One table for every opt-in (D51); the newest row per person and feature is the setting.
feature_choices = Table(
    "feature_choices",
    metadata,
    Column("choice_id", Uuid, primary_key=True),
    _owner(),
    Column("feature", _choice(Feature, "feature"), nullable=False),
    Column("is_on", Boolean, nullable=False),
    Column("notice_version", Integer, nullable=False),
    Column("channel", _choice(AgreementChannel, "feature_channel", 10), nullable=False),
    Column("chosen_at", DateTime(timezone=True), nullable=False),
)
Index(
    "feature_choices_latest",
    feature_choices.c.user_id,
    feature_choices.c.feature,
    feature_choices.c.chosen_at,
)

# Public data with no owner (D53): every fetch kept. A metal's price per gram keeps both
# its sources: the metal's (`source`) and the dollar rate's (`rate_source`).
prices = Table(
    "prices",
    metadata,
    Column("price_id", Uuid, primary_key=True),
    Column("unit", String(3), nullable=False),
    Column("currency", String(3), nullable=False),  # IDR or JPY: a home currency
    Column("price", Numeric(30, PRICE_DIGITS), nullable=False),  # per whole unit, per gram
    Column("source", _choice(PriceSource, "price_source"), nullable=False),
    Column("rate_source", _choice(PriceSource, "price_rate_source"), nullable=True),
    Column("fetched_at", DateTime(timezone=True), nullable=False),
)
Index("prices_latest", prices.c.unit, prices.c.currency, prices.c.fetched_at)

# A person's request to delete their holdings (D57): the 3-day grace, the reminder the day
# before, and when the owner job deleted them. One row per person; asking again starts it
# over. No names or values: the row is also what the 2-a-day cap counts.
holding_deletions = Table(
    "holding_deletions",
    metadata,
    Column("user_id", Uuid, ForeignKey("users.user_id", ondelete="CASCADE"), primary_key=True),
    Column("requested_at", DateTime(timezone=True), nullable=False),
    Column("delete_after", DateTime(timezone=True), nullable=False),
    Column("reminded_at", DateTime(timezone=True), nullable=True),
    Column("deleted_at", DateTime(timezone=True), nullable=True),
)
