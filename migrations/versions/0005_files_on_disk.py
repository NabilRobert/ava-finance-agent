"""Attachment files move to the server's disk (D18): drop the bytes from Postgres.

The sealed file (nonce and ciphertext) is now written to AVA_FILES_DIR, named
by attachment_id (src/ava/file_store.py). Written by hand. No data is moved:
no deployment has stored a file yet.

Revision ID: 0005
Revises: 0004
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_column("attachments", "ciphertext")
    op.drop_column("attachments", "nonce")


def downgrade() -> None:
    # Files written to disk meanwhile are not copied back.
    op.add_column(
        "attachments",
        sa.Column("nonce", sa.LargeBinary(), nullable=False, server_default=sa.text("''::bytea")),
    )
    op.add_column(
        "attachments",
        sa.Column(
            "ciphertext", sa.LargeBinary(), nullable=False, server_default=sa.text("''::bytea")
        ),
    )
