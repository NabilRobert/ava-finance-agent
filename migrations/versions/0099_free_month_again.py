"""The admin may take someone off the free-month list (D161, case 282).

`free_month_fingerprints` (0097) was only read by Ava's login: the owner's login writes it when
an account is deleted. The admin's page now removes an entry, for someone it caught wrongly, so
Ava's login may delete from it, as it may from the blocked list (0052). It still can't write
one, nor change one. Down takes the grant back.

It follows 0097, not 0098: 0098 belongs to the unpaid deletion, which ships later.

Written by hand.

Revision ID: 0099
Revises: 0097
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0099"
down_revision: str | None = "0097"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("GRANT DELETE ON free_month_fingerprints TO ava_app")


def downgrade() -> None:
    op.execute("REVOKE DELETE ON free_month_fingerprints FROM ava_app")
