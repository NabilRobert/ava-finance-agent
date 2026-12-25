"""Where each request came in: `request_channels` (telegram, web or whatsapp).

Yosan at work and the Logs page tag each request with its channel. Each client service
(the bot, the WhatsApp service, the web back end) says which it is on every call, and
Ava's Recorder writes a row here when the request starts (src/ava/request/channel.py).

Its own table, not a column on `requests`: the ingest freezes the columns of the tables it
reads (src/pipeline/ingest/run.py: FROZEN_COLUMNS), so a new column there would stop it on
a pipeline that has already run, and the warehouse needs no channel. The pipeline's login
gets no grant here, as the ingest never reads it.

Older requests get the channel of the Ask exchange that names them, as its request or as
the save of its draft (migration 0029). The rest get no row, "not known": a receipt, a
holding or a web-form draft from before this left no trace of where it came from. The
owner's login runs this and isn't subject to chat_messages' row security (0021), so the
backfill sees every thread.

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
LISTED = ", ".join(f"'{channel}'" for channel in CHANNELS)


def upgrade() -> None:
    op.create_table(
        "request_channels",
        sa.Column(
            "request_id",
            sa.Uuid(),
            sa.ForeignKey("requests.request_id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("channel", sa.String(40), nullable=False),
        sa.CheckConstraint(f"channel IN ({LISTED})", name="request_channel"),
    )
    # DELETE as for grades (0014): deleting an owner deletes their requests, and the rows
    # here go with them (cascade).
    op.execute("GRANT SELECT, INSERT, DELETE ON request_channels TO ava_app")
    # An exchange names a request as its own (request_id) or as its draft's save
    # (confirm_request_id); a request named both ways takes its own exchange's channel.
    op.execute(
        "INSERT INTO request_channels (request_id, channel) "
        "SELECT requests.request_id, chat_messages.channel FROM requests "
        "JOIN chat_messages ON chat_messages.request_id = requests.request_id"
    )
    op.execute(
        "INSERT INTO request_channels (request_id, channel) "
        "SELECT DISTINCT ON (requests.request_id) requests.request_id, chat_messages.channel "
        "FROM requests JOIN chat_messages "
        "ON chat_messages.confirm_request_id = requests.request_id "
        "ORDER BY requests.request_id, chat_messages.created_at "
        "ON CONFLICT (request_id) DO NOTHING"
    )


def downgrade() -> None:
    op.drop_table("request_channels")
