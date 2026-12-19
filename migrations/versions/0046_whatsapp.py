"""WhatsApp, connected by a code (D71): who a WhatsApp chat is, and the codes that connect one.

- `whatsapp_accounts`: one WhatsApp per person, keyed on WhatsApp's id for the chat (its LID
  when WAHA knows it, else `<number>@c.us`). The phone number only when WhatsApp gave it;
  nothing shows it to the admin. Gone with the person.
- `whatsapp_connect_codes`: one live code per person, kept as a SHA-256 hash, for 5 minutes.
  `claimed_by` is the WhatsApp that sent the code and still has to reply "YA".
- `chat_messages.channel` and the entries' `source` gain "whatsapp" (D37, D63).

Both tables are identity tables, outside row-level security like `users` and
`web_signin_tokens` (migration 0021): Yosan reads them before it knows whose request it is.
Additive only. Written by hand.

Revision ID: 0046
Revises: 0045
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0046"
down_revision: str | None = "0045"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CHANNELS_BEFORE = ("telegram", "web")
CHANNELS_AFTER = (*CHANNELS_BEFORE, "whatsapp")
SOURCE_TABLES = ("ledger_entries", "entry_drafts")
WHATSAPP_ID_CHARS = 64  # a LID or `<number>@c.us` is far shorter
PHONE_CHARS = 20  # E.164 allows 15 digits


def _check(name: str, values: tuple[str, ...]) -> str:
    allowed = ", ".join(f"'{value}'" for value in values)
    return f"{name} IN ({allowed})"


def _person_column() -> sa.Column[object]:
    return sa.Column(
        "user_id",
        sa.Uuid(),
        sa.ForeignKey("users.user_id", ondelete="CASCADE"),
        primary_key=True,
    )


def _set_channels(values: tuple[str, ...]) -> None:
    op.drop_constraint("chat_channel", "chat_messages", type_="check")
    op.create_check_constraint("chat_channel", "chat_messages", _check("channel", values))
    for table in SOURCE_TABLES:
        op.drop_constraint("entry_source", table, type_="check")
        op.create_check_constraint("entry_source", table, _check("source", values))


def upgrade() -> None:
    op.create_table(
        "whatsapp_accounts",
        _person_column(),
        sa.Column("whatsapp_id", sa.String(WHATSAPP_ID_CHARS), nullable=False, unique=True),
        sa.Column("phone", sa.String(PHONE_CHARS), nullable=True),
        sa.Column("connected_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "whatsapp_connect_codes",
        _person_column(),
        sa.Column("code_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("claimed_by", sa.String(WHATSAPP_ID_CHARS), nullable=True),
        sa.Column("claimed_phone", sa.String(PHONE_CHARS), nullable=True),
    )
    op.execute(
        "GRANT SELECT, INSERT, UPDATE, DELETE ON whatsapp_accounts, whatsapp_connect_codes "
        "TO ava_app"
    )
    _set_channels(CHANNELS_AFTER)


def downgrade() -> None:
    op.execute("DELETE FROM chat_messages WHERE channel = 'whatsapp'")
    for table in SOURCE_TABLES:
        op.execute(f"UPDATE {table} SET source = NULL WHERE source = 'whatsapp'")
    _set_channels(CHANNELS_BEFORE)
    op.drop_table("whatsapp_connect_codes")
    op.drop_table("whatsapp_accounts")
