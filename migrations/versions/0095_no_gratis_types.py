"""No Gratis plan (D160), first part: the test user mark, the refusal for not paying, the new
reminder kinds and a reminder's own day.

- `users.is_test_user`: true once for every account there when this runs, false for anyone
  who joins later. A test user never pays and is never reminded, frozen or deleted for not
  paying.
- `requests.refusal_reason` may be `unpaid`: frozen for not paying, apart from D102's
  `frozen`, which the person asked for.
- `plan_reminders.kind` may be `extra_day`, `last_extra_day`, `before_deletion`,
  `plan_started` and `active_again`, and a row gets `owed_on`, the person's day it was
  owed: D160's reminders are daily, so the same kind can fall due on two days for one
  plan's end. None on the rows written before.

The lists are written out, as 0078 and 0080 do: a migration is a snapshot.

The downgrade turns `unpaid` refusals into `frozen` ones and deletes the new kinds' rows,
or the old CHECKs refuse them, then drops the two columns.

Never take 0095 down and up again on the live database once new people have joined: the
upgrade marks every account there at that moment as a test user, so they would never pay.

Written by hand.

Revision ID: 0095
Revises: 0094
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0095"
down_revision: str | None = "0094"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

REASONS_BEFORE = (
    "missing_key", "missing_transaction_fields", "unknown_user", "not_a_member",
    "file_too_large", "unsupported_file_type", "overloaded", "budget_exhausted",
    "awaiting_approval", "too_many_files", "agreement_needed", "rate_limited",
    "unsupported_language", "entry_not_found", "assets_off", "too_many_holdings",
    "daily_limit", "frozen", "provider_limit", "question_limit", "receipt_limit",
    "invites_off",
)  # fmt: skip
REASONS_AFTER = (*REASONS_BEFORE, "unpaid")
KINDS_BEFORE = ("ends_soon", "last_day", "on_gratis")
NEW_KINDS = (
    "extra_day", "last_extra_day", "before_deletion", "plan_started", "active_again",
)  # fmt: skip
KINDS_AFTER = (*KINDS_BEFORE, *NEW_KINDS)


def _listed(values: Sequence[str]) -> str:
    return ", ".join(f"'{value}'" for value in values)


def _replace_reasons(reasons: Sequence[str]) -> None:
    op.drop_constraint("refusal_reason", "requests", type_="check")
    op.create_check_constraint(
        "refusal_reason", "requests", f"refusal_reason IN ({_listed(reasons)})"
    )


def _replace_kinds(kinds: Sequence[str]) -> None:
    op.drop_constraint("plan_reminder_kind", "plan_reminders", type_="check")
    op.create_check_constraint(
        "plan_reminder_kind", "plan_reminders", f"kind IN ({_listed(kinds)})"
    )


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("is_test_user", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.execute("UPDATE users SET is_test_user = true")  # everyone here at the deploy
    _replace_reasons(REASONS_AFTER)
    _replace_kinds(KINDS_AFTER)
    op.add_column("plan_reminders", sa.Column("owed_on", sa.Date(), nullable=True))


def downgrade() -> None:
    op.drop_column("plan_reminders", "owed_on")
    op.execute(f"DELETE FROM plan_reminders WHERE kind IN ({_listed(NEW_KINDS)})")
    _replace_kinds(KINDS_BEFORE)
    op.execute("UPDATE requests SET refusal_reason = 'frozen' WHERE refusal_reason = 'unpaid'")
    _replace_reasons(REASONS_BEFORE)
    op.drop_column("users", "is_test_user")
