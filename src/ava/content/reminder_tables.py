"""What Yosan has told people about their plan ending (D137, D138, migration 0080).

`plan_reminders`: one row per reminder owed, written once by Ava's loop when it falls due
(ava/plans/reminders.py), so however many channels read it, it is worked out once. Each
channel stamps its own column when it has told the person: the chat (Telegram at once, or
WhatsApp with the next reply), the email, and the web's pop-up once it was closed. A row
goes with its person (the foreign key cascades). It holds no entry, so no row security,
and it isn't exported: it says only that Yosan reminded them.

The "approved" email is marked on its request instead (`payment_requests.approved_emailed_at`).
"""

from sqlalchemy import Boolean, Column, Date, DateTime, Enum, ForeignKey, Table, Uuid, false

from ava.database.schema import metadata, stored_values
from ava.plans.reminder_kinds import ReminderKind

plan_reminders = Table(
    "plan_reminders",
    metadata,
    Column(
        "user_id",
        Uuid,
        ForeignKey("users.user_id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column(
        "kind",
        Enum(
            ReminderKind,
            name="plan_reminder_kind",
            native_enum=False,
            create_constraint=True,
            length=20,
            values_callable=stored_values,
        ),
        primary_key=True,
    ),
    Column("ends_on", Date, primary_key=True),  # the last day of the plan it is about
    Column("owed_at", DateTime(timezone=True), nullable=False),
    # The person's day it was owed (D160: daily reminders, so part of the key since 0097).
    Column("owed_on", Date, primary_key=True),
    # Its end was a free month cut short (D160), as plan_on said when it was owed.
    Column("is_free_month_used", Boolean, nullable=False, server_default=false()),
    # None until that channel has told the person.
    Column("told_in_chat_at", DateTime(timezone=True), nullable=True),
    Column("emailed_at", DateTime(timezone=True), nullable=True),
    Column("seen_on_web_at", DateTime(timezone=True), nullable=True),
)
