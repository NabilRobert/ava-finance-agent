"""Yosan v2's holdings and prices (D51-D54, migration 0031): what a person owns and owes,
its dated amounts, drafts waiting for ✅, the opt-in record, and the shared prices.

The owner tables are a person's only (no business column until businesses get assets),
behind row-level security like ledger_entries, and they go when their user does (the
foreign keys cascade), so "delete my data" removes them. A person's own asset kinds (D61,
migration 0036) sit beside the fixed list: a holding of one is kind `other` with a link.
`prices` is public data with no owner. Net worth is never stored: src/ava/holdings/worth.py works
it out when read (D54).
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
    false,
    func,
    true,
)
from sqlalchemy.dialects.postgresql import JSONB

from ava.database.schema import metadata, stored_values
from ava.metadata.vocabulary import AgreementChannel, Feature, HoldingKind, HoldingSide, PriceSource
from ava.request.fields import MAX_HOLDING_DESCRIPTION_CHARS

MAX_KIND_NAME_CHARS = 40  # as a custom category's (D60)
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
    # The person's own note (A6). Like the name it passes the sensitive-number check, and
    # Ask never sends it to the model.
    Column("description", String(MAX_HOLDING_DESCRIPTION_CHARS), nullable=True),
    # A listed currency, or XAU or XAG (src/ava/holdings/asset_units.py).
    Column("unit", String(3), nullable=False),
    Column("purchase_price_minor", BigInteger, nullable=True),
    Column("purchase_currency", String(3), nullable=True),
    Column("purchase_on", Date, nullable=True),
    Column("yearly_rate_bps", Integer, nullable=True),
    Column("added_on", Date, nullable=False),  # the history starts here (AS13)
    Column("closed_on", Date, nullable=True),  # sold or paid off (AS8)
    Column("created_at", DateTime(timezone=True), nullable=False),
    # One of the person's own kinds (D61). No delete action: deleting a kind moves its
    # holdings first (src/ava/holdings/custom_holding_kinds.py).
    Column(
        "custom_kind_id",
        Uuid,
        ForeignKey("custom_holding_kinds.kind_id", name="holdings_custom_kind"),
        nullable=True,
    ),
    # The person's own answer for this holding (D103), over its kind's; null follows its kind.
    Column("is_liquid", Boolean, nullable=True),
    CheckConstraint(
        f"yearly_rate_bps BETWEEN -{MAX_YEARLY_RATE_BPS} AND {MAX_YEARLY_RATE_BPS}",
        name="holding_rate_in_range",
    ),
    # A custom kind is valued by hand like property, so its holdings are stored as `other`.
    CheckConstraint(
        "custom_kind_id IS NULL OR kind = 'other'", name="holding_custom_kind_is_other"
    ),
)
Index("holdings_owner", holdings.c.user_id)
Index("holdings_by_custom_kind", holdings.c.custom_kind_id)

# A person's own asset kinds (D61): a tidied name (src/ava/lists/category_names.py), its side,
# and a colour and icon from the set the web draws with. One name per person whatever its
# case, so "saham" can't sit beside "Saham".
custom_holding_kinds = Table(
    "custom_holding_kinds",
    metadata,
    Column("kind_id", Uuid, primary_key=True),
    _owner(),
    Column("name", String(MAX_KIND_NAME_CHARS), nullable=False),
    Column("side", _choice(HoldingSide, "custom_holding_kind_side", 10), nullable=False),
    Column("colour", String(20), nullable=False),
    Column("icon", String(30), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    # Counted as liquid on the Assets page (D95); always false for an owed kind.
    Column("is_liquid", Boolean, nullable=False, server_default=false()),
)
Index(
    "custom_holding_kinds_name",
    custom_holding_kinds.c.user_id,
    func.lower(custom_holding_kinds.c.name),
    unique=True,
)

# What a person chose for a fixed kind (D103): liquid or not, over LIQUID_KINDS
# (src/ava/holdings/worth.py). One row per kind they changed; none keeps Yosan's default.
kind_liquidity = Table(
    "kind_liquidity",
    metadata,
    Column("user_id", Uuid, ForeignKey("users.user_id", ondelete="CASCADE"), primary_key=True),
    Column("kind", _choice(HoldingKind, "kind_liquidity_kind"), primary_key=True),
    Column("is_liquid", Boolean, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),  # when last chosen
)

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
# A person's history, newest day first (migration 0043).
Index("holding_amounts_owner_day", holding_amounts.c.user_id, holding_amounts.c.on_day)

# A payment that lowers a loan (D162, migration 0100): which spending entry, which loan and by
# how much, which may differ from what was spent. What is left is never stored:
# src/ava/holdings/worth.py takes the payments from the last typed amount. Deleting the entry
# or the loan deletes the payment too.
loan_payments = Table(
    "loan_payments",
    metadata,
    Column(
        "entry_id",
        Uuid,
        ForeignKey("ledger_entries.entry_id", ondelete="CASCADE"),
        primary_key=True,  # an entry pays at most one loan
    ),
    Column(
        "holding_id",
        Uuid,
        ForeignKey("holdings.holding_id", ondelete="CASCADE"),
        nullable=False,
    ),
    _owner(),
    Column("on_day", Date, nullable=False),
    Column("amount_minor", BigInteger, nullable=False),  # in the loan's unit
    # True: the person typed this amount for the loan, so it stays when the spending changes.
    Column("is_amount_chosen", Boolean, nullable=False, server_default=false()),
    # False while the entry is changed into something that doesn't pay the loan ("bensin"); the
    # row stays, so changing it back brings the payment back (src/ava/entries/saved_payment.py).
    Column("is_counted", Boolean, nullable=False, server_default=true()),
    # Beside a typed amount of the same day, the later one counts last.
    Column("created_at", DateTime(timezone=True), nullable=False),
    CheckConstraint("amount_minor > 0", name="loan_payment_is_positive"),
)
Index("loan_payments_by_day", loan_payments.c.holding_id, loan_payments.c.on_day)
Index("loan_payments_owner", loan_payments.c.user_id)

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
    Index("holding_drafts_owner", "user_id"),  # migration 0043
    Index("holding_drafts_holding", "holding_id"),  # deletes look rows up by it (migration 0044)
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
