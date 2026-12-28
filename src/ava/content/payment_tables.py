"""Sign-ups for a paid plan and the proofs people send (D132, migration 0079).

`payment_requests`: one row per sign-up. The price is copied from the catalogue as it is
made, so a later price never changes what someone was asked to pay. `code` is unique for
ever and stays on the row, so it is never given out twice; it works only on its own
account, which is why it may be stored readable. Everything goes with the person, but
for the record below.

`payment_proofs`: one row per photo or PDF; the sealed file is on the server's disk
(ava/payments/proof_files.py).

`kept_payments`: what an approved payment of a deleted person leaves behind (D145, migration
0083), with no link to a person (ava/payments/kept_payments.py).
"""

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Table,
    Uuid,
)

from ava.database.schema import metadata, stored_values
from ava.parsing.plan_words import CODE_DIGITS
from ava.payments.vocabulary import OPEN_STATES, RequestState
from ava.plans.catalog import PlanName

MAX_MONTHS = 12  # what one transfer may pay for
MAX_REJECT_REASON_CHARS = 200  # a sentence the person reads; as the admin's freeze reason
KEYED_HASH_LENGTH = 64  # hex of an HMAC-SHA-256, as in account_tables.py

payment_requests = Table(
    "payment_requests",
    metadata,
    Column("request_id", Uuid, primary_key=True),
    Column("user_id", Uuid, ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False),
    Column(
        "plan",
        Enum(
            PlanName,
            name="payment_plan",
            native_enum=False,
            create_constraint=True,
            length=20,
            values_callable=stored_values,
        ),
        nullable=False,
    ),
    Column("months", SmallInteger, nullable=False),
    # The price times the months, fixed at sign-up. Whole rupiah (D39).
    Column("amount_minor", BigInteger, nullable=False),
    Column("currency", String(3), nullable=False),
    Column(
        "state",
        Enum(
            RequestState,
            name="payment_state",
            native_enum=False,
            create_constraint=True,
            length=20,
            values_callable=stored_values,
        ),
        nullable=False,
    ),
    Column("created_at", DateTime(timezone=True), nullable=False),
    # The first proof. It outlives the proofs, which go after a year; None: none was sent.
    Column("proof_sent_at", DateTime(timezone=True), nullable=True),
    # The last approval, rejection, cancel or undo; None before any. Proofs are kept for a
    # while from here, and a new try's proofs are counted from here.
    Column("decided_at", DateTime(timezone=True), nullable=True),
    Column("reject_reason", String(MAX_REJECT_REASON_CHARS), nullable=True),  # None: not rejected
    Column("code", String(CODE_DIGITS), nullable=True, unique=True),  # None: never approved
    # The first of its paid days, when the plan starts by itself; None: never approved.
    Column("starts_by", Date, nullable=True),
    # When its "approved" email went (D138, migration 0080); None: not sent, or no email.
    Column("approved_emailed_at", DateTime(timezone=True), nullable=True),
    # The paid days this request opened; None before approval and after an undo.
    Column(
        "period_id", Uuid, ForeignKey("paid_periods.period_id", ondelete="SET NULL"), nullable=True
    ),
    Column("returned_at", DateTime(timezone=True), nullable=True),  # None: nothing sent back
    # When an approval or rejection began to wait for the person's next WhatsApp message;
    # None when nothing is owed, or Telegram told them (D117's way).
    Column("whatsapp_notice_due_at", DateTime(timezone=True), nullable=True),
    # When a return began to wait for that message (D146, migration 0084): a mark of its own,
    # as a decision can be waiting beside it. None: nothing sent back, told, or no WhatsApp.
    Column("whatsapp_return_due_at", DateTime(timezone=True), nullable=True),
    CheckConstraint(f"months BETWEEN 1 AND {MAX_MONTHS}", name="payment_months"),
    CheckConstraint("amount_minor > 0", name="payment_amount"),
    CheckConstraint("(code IS NULL) = (starts_by IS NULL)", name="payment_code_has_a_start"),
    Index("payment_requests_newest", "created_at"),
    Index("payment_requests_person", "user_id", "created_at"),
)
Index(
    "payment_requests_one_open",
    payment_requests.c.user_id,
    unique=True,
    postgresql_where=payment_requests.c.state.in_(OPEN_STATES),
)

payment_proofs = Table(
    "payment_proofs",
    metadata,
    Column("proof_id", Uuid, primary_key=True),
    Column(
        "request_id",
        Uuid,
        ForeignKey("payment_requests.request_id", ondelete="CASCADE"),
        nullable=False,
    ),
    Column("media_type", String(40), nullable=False),
    Column("size_bytes", Integer, nullable=False),
    # A keyed hash of the file as it was sent, so the same one sent again is kept once.
    Column("sent_hash", String(KEYED_HASH_LENGTH), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Index("payment_proofs_request", "request_id"),
)

kept_payments = Table(
    "kept_payments",
    metadata,
    # The deleted request's own id, so a deletion done twice keeps one record.
    Column("request_id", Uuid, primary_key=True),
    Column("approved_at", DateTime(timezone=True), nullable=False),
    Column("code", String(CODE_DIGITS), nullable=False),
    Column(
        "plan",
        Enum(
            PlanName,
            name="kept_payment_plan",
            native_enum=False,
            create_constraint=True,
            length=20,
            values_callable=stored_values,
        ),
        nullable=False,
    ),
    Column("months", SmallInteger, nullable=False),
    Column("amount_minor", BigInteger, nullable=False),  # whole rupiah (D39)
    Column("currency", String(3), nullable=False),
    Column("returned_at", DateTime(timezone=True), nullable=True),  # None: nothing sent back
    Column("first_day", Date, nullable=True),  # the paid days; None if they were gone already
    Column("last_day", Date, nullable=True),
    Column("username", String(64), nullable=True),  # Yosan's (D144); None: none, or not agreed
    Column("display_name", String(200), nullable=True),  # None: as for the username
    Column("deleted_on", Date, nullable=False),  # the admin's day (WIB)
)
