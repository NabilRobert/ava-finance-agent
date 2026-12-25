"""Where each request came in: `requests.channel` (telegram, web or whatsapp).

Yosan at work and the Logs page tag each request with its channel. Each client service
(the bot, the WhatsApp service, the web back end) says which it is on every call, and
Ava's Recorder writes it with the request (src/ava/request/channel.py).

Older requests get the channel of the Ask exchange that names them, as its request or as
the save of its draft (migration 0029). The rest stay null, "not known": a receipt, a
holding or a web-form draft from before this left no trace of where it came from. The
backfill leaves `updated_at` alone: the warehouse doesn't read the channel, so the ingest
needn't read those rows again.

Text with a CHECK, like every metadata vocabulary column. Nullable, so it changes no
existing row's meaning and the schema version stays 1. The owner's login runs this and
isn't subject to chat_messages' row security (0021), so the backfill sees every thread.

Written by hand.

Revision ID: 0068
Revises: 0067
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0068"
down_revision: str | None = "0067"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CHANNELS = ("telegram", "web", "whatsapp")  # ChatChannel's values on 2026-12-25


def upgrade() -> None:
    op.add_column("requests", sa.Column("channel", sa.String(40), nullable=True))
    listed = ", ".join(f"'{channel}'" for channel in CHANNELS)
    op.create_check_constraint("request_channel", "requests", f"channel IN ({listed})")
    op.execute(
        "UPDATE requests SET channel = chat_messages.channel FROM chat_messages "
        "WHERE chat_messages.request_id = requests.request_id"
    )
    op.execute(
        "UPDATE requests SET channel = chat_messages.channel FROM chat_messages "
        "WHERE chat_messages.confirm_request_id = requests.request_id "
        "AND requests.channel IS NULL"
    )


def downgrade() -> None:
    op.drop_column("requests", "channel")
