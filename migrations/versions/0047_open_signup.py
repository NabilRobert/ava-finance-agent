"""Open sign-up for personal use, email sign-in, and ending web sessions from the server.

- `users` gains `sessions_valid_after`: "sign out everywhere" sets it, and a web session
  that signed in before it stops working.
- `account_emails`: one verified email per account, an optional Argon2id password hash
  and its wrong tries in the current 15 minutes.
  `email_key` (case and Gmail aliases folded) is unique: one account per inbox.
- `email_codes`: the 6-digit code mailed to an address, kept as keyed hashes only.
- `chat_connect_codes`: the one-time token behind "Connect Telegram".
- `web_signin_tokens` gains the link's second half, a 6-digit code, and the wrong tries
  left. Links already sent have no code, so they are dropped: send /web again.
- Personal accounts no longer wait for the admin (D78). Everyone still `pending` is let
  in and `approval_requests` is dropped; they had already accepted the agreement on
  Telegram. From here on, `pending` on a person means a web sign-up that hasn't connected
  a chat yet. Businesses and memberships keep their own `pending` (D79).

Written by hand. Numbered 0047: it merges after the foreign-key indexes (0044), the
capacity fixes (0045) and WhatsApp (0046), so its `down_revision` is 0046 once this
branch sits on theirs; until then it follows 0043, the last one on main.

Revision ID: 0047
Revises: 0043
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0047"
down_revision: str | None = "0043"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

KEYED_HASH = sa.String(length=64)
NEW_TABLES = ("account_emails", "email_codes", "chat_connect_codes")


def _create_tables() -> None:
    op.create_table(
        "account_emails",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("email", sa.String(length=254), nullable=False),
        sa.Column("email_key", sa.String(length=254), nullable=False),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("password_hash", sa.String(length=200), nullable=True),
        sa.Column("password_set_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("password_failures", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("password_window_started_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.user_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id"),
        sa.UniqueConstraint("email_key"),
    )
    op.create_table(
        "email_codes",
        sa.Column("address_hash", KEYED_HASH, nullable=False),
        sa.Column("code_hash", KEYED_HASH, nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("tries_left", sa.Integer(), nullable=False),
        sa.Column("window_started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("sent_in_window", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("address_hash"),
    )
    op.create_table(
        "chat_connect_codes",
        sa.Column("token_hash", KEYED_HASH, nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("claimed_by_telegram_id", sa.BigInteger(), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.user_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("token_hash"),
        sa.UniqueConstraint("user_id"),
    )
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {', '.join(NEW_TABLES)} TO ava_app")


def upgrade() -> None:
    op.add_column(
        "users", sa.Column("sessions_valid_after", sa.DateTime(timezone=True), nullable=True)
    )
    _create_tables()
    op.execute("DELETE FROM web_signin_tokens")
    op.add_column("web_signin_tokens", sa.Column("code_hash", KEYED_HASH, nullable=False))
    op.add_column("web_signin_tokens", sa.Column("tries_left", sa.Integer(), nullable=False))
    op.execute("UPDATE users SET approval_status = 'approved' WHERE approval_status = 'pending'")
    op.drop_table("approval_requests")


def downgrade() -> None:
    # The people let in stay in: nobody is put back in a queue they already left.
    op.create_table(
        "approval_requests",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("display_name", sa.String(length=200), nullable=False),
        sa.Column("username", sa.String(length=64), nullable=True),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.user_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id"),
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON approval_requests TO ava_app")
    op.drop_column("web_signin_tokens", "tries_left")
    op.drop_column("web_signin_tokens", "code_hash")
    for table in reversed(NEW_TABLES):
        op.drop_table(table)
    op.drop_column("users", "sessions_valid_after")
