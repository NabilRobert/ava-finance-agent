"""Paid periods: the days a person's paid plan covers (D129, migration 0078).

A row is one stretch, first and last day included, in the person's own zone. Paying early
adds a row after the current end. The admin's payments (S3) write them; Ask and receipts
only read them (ava/plans/plan_on.py). A row goes when its person does: the foreign key
cascades, so a deletion, and a deletion re-applied after a restore, takes them too.
Kept apart from tables.py, which is already at its size limit.
"""

from sqlalchemy import (
    CheckConstraint,
    Column,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Table,
    Uuid,
)

from ava.database.schema import metadata, stored_values
from ava.plans.catalog import PlanName

paid_periods = Table(
    "paid_periods",
    metadata,
    Column("period_id", Uuid, primary_key=True),
    Column("user_id", Uuid, ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False),
    Column(
        "plan",
        Enum(
            PlanName,
            name="paid_plan",
            native_enum=False,
            create_constraint=True,
            length=20,
            values_callable=stored_values,
        ),
        nullable=False,
    ),
    Column("first_day", Date, nullable=False),
    Column("last_day", Date, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    CheckConstraint("first_day <= last_day", name="paid_period_days"),
    Index("paid_periods_person", "user_id", "last_day"),
)
