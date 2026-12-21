"""WhatsApp sign-up in the chat (D89): accepting there, and fixes told with the next reply.

- `agreement_acceptances.channel` gains "whatsapp": a stranger accepts the agreement by
  typing "setuju" in Yosan's WhatsApp chat, as a Telegram newcomer taps Accept.
  `feature_choices.channel` shares the vocabulary, so it gains the value too; WhatsApp
  offers no feature switch yet.
- `entry_fixes.whatsapp_due`: the admin fixed an entry of someone whose only chat is
  WhatsApp. Yosan never starts a WhatsApp chat (W1), so the fix is told with their next
  reply, and the flag goes back to false as it's handed over. The fix's details stay in
  `entry_fixes`, under its row security; no copy of them is made. Ava's login may update
  this one column and nothing else, so the record of each fix stays as written.

Additive only. Written by hand.

Revision ID: 0050
Revises: 0049
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0050"
down_revision: str | None = "0049"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CHANNELS_BEFORE = ("bot", "web")
CHANNELS_AFTER = (*CHANNELS_BEFORE, "whatsapp")


# Each constraint on a column that holds an AgreementChannel, with its table.
CHANNEL_CHECKS = (
    ("agreement_channel", "agreement_acceptances"),
    ("feature_channel", "feature_choices"),
)


def _set_channels(values: tuple[str, ...]) -> None:
    allowed = ", ".join(f"'{value}'" for value in values)
    for constraint, table in CHANNEL_CHECKS:
        op.drop_constraint(constraint, table, type_="check")
        op.create_check_constraint(constraint, table, f"channel IN ({allowed})")


def upgrade() -> None:
    _set_channels(CHANNELS_AFTER)
    op.add_column(
        "entry_fixes",
        sa.Column("whatsapp_due", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.execute("GRANT UPDATE (whatsapp_due) ON entry_fixes TO ava_app")


def downgrade() -> None:
    op.execute("REVOKE UPDATE (whatsapp_due) ON entry_fixes FROM ava_app")
    op.drop_column("entry_fixes", "whatsapp_due")
    # An acceptance made on WhatsApp has no older channel to become. Its person keeps their
    # data and is asked to accept again on Telegram or the web, as for a new version.
    op.execute("DELETE FROM agreement_acceptances WHERE channel = 'whatsapp'")
    op.execute("DELETE FROM feature_choices WHERE channel = 'whatsapp'")
    _set_channels(CHANNELS_BEFORE)
