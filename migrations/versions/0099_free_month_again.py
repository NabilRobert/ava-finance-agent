"""The admin may let someone have the free month again (D161, cases 282 and 290).

`free_month_fingerprints` (0097) was only read by Ava's login: the owner's login writes it when
an account is deleted. The admin's page now removes an entry, for someone it caught wrongly, so
Ava's login may delete from it, as it may from the blocked list (0052). It still can't write
one, nor change one.

`users.is_free_month_given`: the admin gave this person their free month, so an identifier they
connect later, still on the list from a deleted account, never cuts it. False for everyone at
first, and for each new account. Ava's login may already update `users` (0003).

Down takes the grant back and drops the column.

An earlier draft of 0099, never released, had only the grant. A local database that ran it has
no such column and must be rebuilt.

It follows 0097, not 0098: 0098 belongs to the unpaid deletion, which ships later.

Written by hand.

Revision ID: 0099
Revises: 0097
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0099"
down_revision: str | None = "0097"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("GRANT DELETE ON free_month_fingerprints TO ava_app")
    op.add_column(
        "users",
        sa.Column("is_free_month_given", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    op.drop_column("users", "is_free_month_given")
    op.execute("REVOKE DELETE ON free_month_fingerprints FROM ava_app")
