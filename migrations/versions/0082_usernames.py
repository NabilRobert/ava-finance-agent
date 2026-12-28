"""A username for every person in Yosan (D144).

`users.yosan_username` sits on the person's existing row, so it belongs to the same user_id
as their entries, plan and payments; no other row is touched. Everyone starts with None,
"not set yet": the migration makes up no names, and a suggestion is only saved when the
person confirms it. A unique index on lower(yosan_username) keeps two people apart whatever
the case, and a check repeats the rule in src/ava/people/usernames.py.

`users.username_asked_at` is when the chat last asked them to set one (a notice, then at
most once a week). `username_changes` records each change of a set username, for the limit
of 3 in 30 days; the rows go with their person.

The downgrade drops the table, the index, the check and both columns.

Written by hand.

Revision ID: 0082
Revises: 0080
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0082"
down_revision: str | None = "0080"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# usernames.py: USERNAME_PATTERN, anchored here as Postgres's ~ matches anywhere.
FORMAT = "yosan_username ~ '^[a-z][a-z0-9._]{2,19}$'"


def upgrade() -> None:
    op.add_column("users", sa.Column("yosan_username", sa.String(20), nullable=True))
    op.add_column(
        "users", sa.Column("username_asked_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.create_check_constraint("users_yosan_username_format", "users", FORMAT)
    op.execute("CREATE UNIQUE INDEX users_yosan_username ON users (lower(yosan_username))")
    op.create_table(
        "username_changes",
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("users.user_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("changed_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("username_changes_user", "username_changes", ["user_id", "changed_at"])
    op.execute("GRANT SELECT, INSERT ON username_changes TO ava_app")


def downgrade() -> None:
    op.drop_table("username_changes")
    op.execute("DROP INDEX users_yosan_username")
    op.drop_constraint("users_yosan_username_format", "users")
    op.drop_column("users", "username_asked_at")
    op.drop_column("users", "yosan_username")
