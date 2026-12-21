"""The blocked list keeps a blocked person's email too (bug 86, D94).

When the purge deletes a blocked person, it already keeps fingerprints of their chat
identifiers (D91, migration 0052). With web sign-up, their email could open a new account
with a fresh chat, so the email's key (`email_address.py: email_key`) is fingerprinted as
well: `identifier_kind` may now be "email". Going back removes the email entries first, as
the older check can't hold them.

Written by hand.

Revision ID: 0056
Revises: 0055
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0056"
down_revision: str | None = "0055"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

KINDS_BEFORE = ("telegram", "whatsapp", "phone")
KINDS_AFTER = (*KINDS_BEFORE, "email")


def _replace_check(kinds: tuple[str, ...]) -> None:
    allowed = ", ".join(f"'{kind}'" for kind in kinds)
    op.drop_constraint("identifier_kind", "blocked_fingerprints", type_="check")
    op.create_check_constraint(
        "identifier_kind", "blocked_fingerprints", f"identifier_kind IN ({allowed})"
    )


def upgrade() -> None:
    _replace_check(KINDS_AFTER)


def downgrade() -> None:
    op.execute("DELETE FROM blocked_fingerprints WHERE identifier_kind = 'email'")
    _replace_check(KINDS_BEFORE)
