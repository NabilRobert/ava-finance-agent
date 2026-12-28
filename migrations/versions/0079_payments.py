"""Paying for a plan (D132): sign-ups for a paid plan, and the proofs people send.

`payment_requests` holds one row per sign-up, with its state, its price as it was then, and
the code an approval gives. A partial unique index keeps one open request per person, and
the code's unique constraint keeps any code from being given out twice. `proof_sent_at` is
the first proof's time: it stays when `ava purge` removes the proofs. `payment_proofs` holds
a row per photo or PDF; the sealed files are on the server's disk, never here. Both go with
their person (the foreign keys cascade). They name a person but hold no entry, like
`paid_periods`, so they have no row security.

Ava's login may now also move and remove a paid period: a code sent early starts the plan
sooner, and the admin's undo takes the days back.

The downgrade drops both tables. The proof files stay on disk, sealed; `ava purge` removes
them once the tables are back.

Written by hand.

Revision ID: 0079
Revises: 0078
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0079"
down_revision: str | None = "0078"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

STATES = "'waiting_payment', 'proof_sent', 'rejected', 'approved', 'active', 'cancelled', 'undone'"
OPEN = "'waiting_payment', 'proof_sent', 'rejected', 'approved'"


def upgrade() -> None:
    op.create_table(
        "payment_requests",
        sa.Column("request_id", sa.Uuid(), primary_key=True),
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("users.user_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "plan",
            sa.String(20),
            sa.CheckConstraint("plan IN ('gratis', 'pribadi')", name="payment_plan"),
            nullable=False,
        ),
        sa.Column("months", sa.SmallInteger(), nullable=False),
        sa.Column("amount_minor", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column(
            "state",
            sa.String(20),
            sa.CheckConstraint(f"state IN ({STATES})", name="payment_state"),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("proof_sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reject_reason", sa.String(200), nullable=True),
        sa.Column("code", sa.String(5), nullable=True, unique=True),
        sa.Column("starts_by", sa.Date(), nullable=True),
        sa.Column(
            "period_id",
            sa.Uuid(),
            sa.ForeignKey("paid_periods.period_id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("returned_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("whatsapp_notice_due_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("months BETWEEN 1 AND 12", name="payment_months"),
        sa.CheckConstraint("amount_minor > 0", name="payment_amount"),
        sa.CheckConstraint("(code IS NULL) = (starts_by IS NULL)", name="payment_code_has_a_start"),
    )
    op.create_index("payment_requests_newest", "payment_requests", ["created_at"])
    op.create_index("payment_requests_person", "payment_requests", ["user_id", "created_at"])
    op.create_index(
        "payment_requests_one_open",
        "payment_requests",
        ["user_id"],
        unique=True,
        postgresql_where=sa.text(f"state IN ({OPEN})"),
    )
    op.create_table(
        "payment_proofs",
        sa.Column("proof_id", sa.Uuid(), primary_key=True),
        sa.Column(
            "request_id",
            sa.Uuid(),
            sa.ForeignKey("payment_requests.request_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("media_type", sa.String(40), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("sent_hash", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("payment_proofs_request", "payment_proofs", ["request_id"])
    op.execute("GRANT SELECT, INSERT, UPDATE ON payment_requests TO ava_app")
    op.execute("GRANT SELECT, INSERT ON payment_proofs TO ava_app")
    op.execute("GRANT UPDATE, DELETE ON paid_periods TO ava_app")


def downgrade() -> None:
    op.execute("REVOKE UPDATE, DELETE ON paid_periods FROM ava_app")
    op.drop_table("payment_proofs")
    op.drop_table("payment_requests")
