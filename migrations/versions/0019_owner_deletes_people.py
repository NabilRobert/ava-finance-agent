"""Only the owner's login deletes people (D38, rule 8, as the tracker's 0006_owner_deletes).

Ava's own login loses DELETE on users and businesses: deleting a person or a business is
the daily `ava purge-deletions` job's, run with the owner's login, at most two a day.
Rows that hang off them (memberships, invites, drafts) still go with them by cascade.

It also loses DELETE on owner_keys: destroying a data key makes every receipt and Ask
message of that owner unreadable, and only the deletion job should be able to do that.
A runaway or taken-over Ava could otherwise wipe everyone's keys without deleting a
single person. Written by hand.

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
    op.execute("REVOKE DELETE ON users, businesses, owner_keys FROM ava_app")


def downgrade() -> None:
    op.execute("GRANT DELETE ON users, businesses, owner_keys TO ava_app")
