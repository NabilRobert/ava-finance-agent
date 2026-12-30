"""The free month once per person (D160): its own list of keyed fingerprints, and the day a
returning person's free month ended.

- `free_month_fingerprints`: keyed fingerprints (HMAC, plans/free_month_list.py) of the
  Telegram id, WhatsApp id, phone and email's key of an account deleted after its free month
  had begun. Like the blocked list (0052) it holds no name and no Yosan id, so it sits outside
  row-level security: the owner's login writes it at the deletion, Ava's login only reads it.
- `users.free_month_ends_on`: set once, when a newcomer's identifier matches the list, to the
  day before the match was found. Empty: a full month. Never set for a test user, never moved.
- `plan_reminders.owed_on` joins the key (D160: daily reminders), so a kind is written once a
  day, not once a plan. Rows from before 0095 get the day they were owed in the person's zone.
  Down keeps the first row of each kind and end, as the old key allows only one.
- Gratis's reminder kind `on_gratis` and its bell kind `plan_ended` go: nothing writes them
  since D160, so their rows (none outside tests) are deleted and the kinds' CHECK drops it.
  Down puts the kind back in the CHECK, not the rows.
- Ava may delete a plan-start notice that stopped being true (an approval undone, or days
  the code moved): `plans/plan_starts.py: forget_untrue_starts`. Down takes the grant back.
- `plan_reminders.is_free_month_used`: the reminder's end was a free month cut short, as
  plan_on worked it out when the reminder was owed; the email and the web read it from here.

Written by hand.

Revision ID: 0097
Revises: 0096
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0097"
down_revision: str | None = "0096"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

KINDS = ("telegram", "whatsapp", "phone", "email")
REMINDERS_KEY = "plan_reminders_pkey"
OLD_KEY = ("user_id", "kind", "ends_on")
# The reminder kinds as 0095 left them, and without Gratis's.
KINDS_WITH_GRATIS = (
    "ends_soon", "last_day", "on_gratis", "extra_day", "last_extra_day", "before_deletion",
    "plan_started", "active_again",
)  # fmt: skip
KINDS_AFTER = tuple(kind for kind in KINDS_WITH_GRATIS if kind != "on_gratis")
DEFAULT_TIME_ZONE = "Asia/Jakarta"  # src/ava/people/default_zone.py, as it was at 0097


def upgrade() -> None:
    allowed = ", ".join(f"'{kind}'" for kind in KINDS)
    op.create_table(
        "free_month_fingerprints",
        sa.Column("fingerprint", sa.String(64), primary_key=True),
        sa.Column("identifier_kind", sa.String(16), nullable=False),
        sa.Column("listed_on", sa.Date(), nullable=False),
        sa.CheckConstraint(f"identifier_kind IN ({allowed})", name="free_month_identifier_kind"),
    )
    op.execute("GRANT SELECT ON free_month_fingerprints TO ava_app")
    op.add_column("users", sa.Column("free_month_ends_on", sa.Date(), nullable=True))
    _key_reminders_by_day()
    op.add_column(
        "plan_reminders",
        sa.Column("is_free_month_used", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.execute("DELETE FROM plan_reminders WHERE kind = 'on_gratis'")
    op.execute("DELETE FROM person_notices WHERE kind = 'plan_ended'")
    _replace_kinds(KINDS_AFTER)
    op.execute("GRANT DELETE ON plan_reminders TO ava_app")


def _replace_kinds(kinds: Sequence[str]) -> None:
    listed = ", ".join(f"'{kind}'" for kind in kinds)
    op.drop_constraint("plan_reminder_kind", "plan_reminders", type_="check")
    op.create_check_constraint("plan_reminder_kind", "plan_reminders", f"kind IN ({listed})")


def _key_reminders_by_day() -> None:
    op.execute(
        f"""
        UPDATE plan_reminders AS reminder
        SET owed_on = (reminder.owed_at AT TIME ZONE
                       COALESCE(person.time_zone, '{DEFAULT_TIME_ZONE}'))::date
        FROM users AS person
        WHERE person.user_id = reminder.user_id AND reminder.owed_on IS NULL
        """
    )
    op.alter_column("plan_reminders", "owed_on", nullable=False)
    op.drop_constraint(REMINDERS_KEY, "plan_reminders", type_="primary")
    op.create_primary_key(REMINDERS_KEY, "plan_reminders", [*OLD_KEY, "owed_on"])


def downgrade() -> None:
    op.execute("REVOKE DELETE ON plan_reminders FROM ava_app")
    _replace_kinds(KINDS_WITH_GRATIS)
    op.execute(
        """
        DELETE FROM plan_reminders AS later
        USING plan_reminders AS first
        WHERE later.user_id = first.user_id AND later.kind = first.kind
          AND later.ends_on = first.ends_on AND later.owed_on > first.owed_on
        """
    )
    op.drop_constraint(REMINDERS_KEY, "plan_reminders", type_="primary")
    op.create_primary_key(REMINDERS_KEY, "plan_reminders", list(OLD_KEY))
    op.drop_column("plan_reminders", "is_free_month_used")
    op.alter_column("plan_reminders", "owed_on", nullable=True)
    op.drop_column("users", "free_month_ends_on")
    op.drop_table("free_month_fingerprints")
