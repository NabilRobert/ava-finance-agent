"""Only the owner's login deletes people (D38, rule 8, as the tracker's 0006_owner_deletes).

Ava's own login loses DELETE on users and businesses: deleting a person or a business is
the daily `ava purge-deletions` job's, run with the owner's login, at most two a day.
Rows that hang off them (memberships, invites, drafts) still go with them by cascade.
Written by hand.

Stacked after the user agreement (0016) and Ask as chat (0017) once those land; until
then it follows names (0015) directly.

Revision ID: 0019
Revises: 0018
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0019"
down_revision: str | None = "0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("REVOKE DELETE ON users, businesses FROM ava_app")


def downgrade() -> None:
    op.execute("GRANT DELETE ON users, businesses TO ava_app")
