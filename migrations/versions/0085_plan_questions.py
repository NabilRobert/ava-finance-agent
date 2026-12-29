"""Plan questions read by code (D147): their route, and how they were answered.

The route `plan_question`: a question about Yosan's plans, read by code and
answered with a fixed line pointing to Paket, with no model. Kept in `request_routes` like
every route, so the admin sees how many plan questions Tanya took. The route is text with a
CHECK listing its values, so the new value replaces that constraint, as 0077 did.

A migration is a snapshot, so the list is written out rather than read from 0077 or the
Route enum; tests/repo/test_every_route_is_stored.py fails if a route is missing.

`plan_question_counts`: a number per day, topic and outcome (answered, picked from the menu,
or gone to the model), with no person, request or text, so missing words show without
keeping anybody's message.

Written by hand.

Revision ID: 0085
Revises: 0084
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0085"
down_revision: str | None = "0084"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ROUTES_BEFORE = (
    "agent", "secrets", "other_account", "advice", "off_topic", "about_what", "about_how",
    "about_who", "holding_value", "holdings_list", "owed_total", "greeting", "thanks",
    "no_words", "help_delete", "help_receipt", "help_currency", "help_budget", "plain_question",
)  # fmt: skip
ROUTES_AFTER = (*ROUTES_BEFORE, "plan_question")


def _replace_check(routes: tuple[str, ...]) -> None:
    allowed = ", ".join(f"'{route}'" for route in routes)
    op.drop_constraint("request_route", "request_routes", type_="check")
    op.create_check_constraint("request_route", "request_routes", f"route IN ({allowed})")


def upgrade() -> None:
    _replace_check(ROUTES_AFTER)
    op.create_table(
        "plan_question_counts",
        sa.Column("day", sa.Date(), primary_key=True),
        sa.Column("topic", sa.String(40), primary_key=True),
        sa.Column("outcome", sa.String(20), primary_key=True),
        sa.Column("count", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "outcome IN ('answered', 'picked', 'to_model')", name="plan_question_outcome"
        ),
        sa.CheckConstraint("count > 0", name="plan_question_count"),
    )
    # Ava adds to a count and the admin reads them; nothing is ever deleted one by one.
    op.execute("GRANT SELECT, INSERT, UPDATE ON plan_question_counts TO ava_app")


def downgrade() -> None:
    op.drop_table("plan_question_counts")
    # Before D147 the agent answered these questions.
    op.execute("UPDATE request_routes SET route = 'agent' WHERE route = 'plan_question'")
    _replace_check(ROUTES_BEFORE)
