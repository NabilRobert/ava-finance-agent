"""Paid periods, and the questions a model answered, for the plans' limits (D129,
migration 0078).

`paid_periods`: the days a person's paid plan covers.
A row is one stretch, first and last day included, in the person's own zone. Paying early
adds a row after the current end. The admin's payments (S3) write them; Ask and receipts
only read them (ava/plans/plan_on.py). A row goes when its person does: the foreign key
cascades, so a deletion, and a deletion re-applied after a restore, takes them too.

`model_questions`: one row per question given a place in the model's line, written in the
same transaction as its request's first row. A cached answer, a fixed line and a plain
question (D125) write none, so only what a model answers counts. A question whose answer
then fails still has its row; the count leaves it out by its request's status. Rows go
with the person or the business.

`plan_question_counts`: how plan messages were answered, a number per day, topic and
outcome (D147), so the topics people pick from the menu, or that reach the model, show
which words are missing, without keeping anybody's message. No person, request or text.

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
    Integer,
    String,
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

model_questions = Table(
    "model_questions",
    metadata,
    Column("request_id", Uuid, primary_key=True),
    Column("user_id", Uuid, ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False),
    # The business it was asked in; None for the person's own questions, or once that
    # business is deleted: the question still counts toward the month.
    Column(
        "business_id",
        Uuid,
        ForeignKey("businesses.business_id", ondelete="SET NULL"),
        nullable=True,
    ),
    Column("asked_at", DateTime(timezone=True), nullable=False),
    Index("model_questions_person", "user_id", "asked_at"),
)

plan_question_counts = Table(
    "plan_question_counts",
    metadata,
    Column("day", Date, primary_key=True),  # the admin's day (payments/admin_filters.py)
    # A PlanTopic value, "menu" for the menu shown, or "unread" for a plan word that went
    # on to the model. Not a CHECK: a new topic is a new words file, not a migration.
    Column("topic", String(40), primary_key=True),
    Column("outcome", String(20), primary_key=True),
    Column("count", Integer, nullable=False),
    CheckConstraint("outcome IN ('answered', 'picked', 'to_model')", name="plan_question_outcome"),
    CheckConstraint("count > 0", name="plan_question_count"),
)
