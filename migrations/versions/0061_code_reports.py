"""Reporting a sign-in code nobody asked for (D97), into the reports inbox (D98).

- `email_code_reports`: the one-time "Report it" token each code email carries, kept only
  as a keyed hash beside the keyed hash of the address it went to, the account that inbox
  is on (who reported, and hears the admin's decision; only an inbox on an account gets
  a link) and when it stops working.
- `email_codes.paused_until`: a report pauses the address's codes for a day; None while
  nothing is paused.
- `reports` takes the new kind "code" from the new channel "email", with the reported
  inbox's keyed hash (`address_hash`, so rejecting the report can lift the pause) and the
  admin's typed `reason` for the decision.
- `reports.reference`: every report's short code ("3F2A6C"), unique, which the person sees
  and the admin's inbox finds. Reports kept before get one from the start of their id.

Going back removes the code reports first, as the older checks can't hold them.

Written by hand.

Revision ID: 0061
Revises: 0060
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0061"
down_revision: str | None = "0060"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

KEYED_HASH_LENGTH = 64  # hex of an HMAC-SHA-256, as in content/account_tables.py
MAX_REASON_CHARS = 500  # as content/report_tables.py
REFERENCE_LENGTH = 6  # as content/report_tables.py
KINDS_BEFORE = ("bug", "idea")
CHANNELS_BEFORE = ("web", "telegram", "whatsapp")


def _listed(words: tuple[str, ...]) -> str:
    return ", ".join(f"'{word}'" for word in words)


def _replace_checks(kinds: tuple[str, ...], channels: tuple[str, ...]) -> None:
    op.drop_constraint("report_kind", "reports", type_="check")
    op.create_check_constraint("report_kind", "reports", f"kind IN ({_listed(kinds)})")
    op.drop_constraint("report_channel", "reports", type_="check")
    op.create_check_constraint("report_channel", "reports", f"channel IN ({_listed(channels)})")


def _add_references() -> None:
    """Earlier reports take the start of their id, which is unique enough for the handful
    kept while reports were off; new ones draw a random code (reports/reference.py)."""
    op.add_column("reports", sa.Column("reference", sa.String(REFERENCE_LENGTH), nullable=True))
    op.execute(
        "UPDATE reports SET reference = "
        f"upper(substr(replace(report_id::text, '-', ''), 1, {REFERENCE_LENGTH}))"
    )
    op.alter_column("reports", "reference", nullable=False)
    op.create_unique_constraint("reports_reference", "reports", ["reference"])


def upgrade() -> None:
    op.add_column(
        "email_codes", sa.Column("paused_until", sa.DateTime(timezone=True), nullable=True)
    )
    op.create_table(
        "email_code_reports",
        sa.Column("token_hash", sa.String(KEYED_HASH_LENGTH), primary_key=True),
        sa.Column("address_hash", sa.String(KEYED_HASH_LENGTH), nullable=False),
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("users.user_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON email_code_reports TO ava_app")
    op.add_column("reports", sa.Column("reason", sa.String(MAX_REASON_CHARS), nullable=True))
    op.add_column("reports", sa.Column("address_hash", sa.String(KEYED_HASH_LENGTH), nullable=True))
    _replace_checks((*KINDS_BEFORE, "code"), (*CHANNELS_BEFORE, "email"))
    _add_references()
    op.create_check_constraint(
        "report_code_inbox", "reports", "(kind = 'code') = (address_hash IS NOT NULL)"
    )


def downgrade() -> None:
    op.execute("DELETE FROM reports WHERE kind = 'code'")
    op.drop_constraint("report_code_inbox", "reports", type_="check")
    _replace_checks(KINDS_BEFORE, CHANNELS_BEFORE)
    op.drop_column("reports", "reference")
    op.drop_column("reports", "address_hash")
    op.drop_column("reports", "reason")
    op.drop_table("email_code_reports")
    op.drop_column("email_codes", "paused_until")
