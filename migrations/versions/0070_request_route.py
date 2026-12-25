"""Which path Ask's router took for each question: `request_routes` (D112).

Small talk (a greeting, thanks, a message with no words) is answered by a fixed line with
no model, and is left out of the 30 questions a day (D66). Every other question counts,
fixed refusals included: a refusal is still judged, and a stream of long ones drained the
shared daily budget when they counted for nothing (bug hunt 114 re-check). Telling them
apart needs the route kept with each question; Ava writes a row here when a question is
admitted (src/ava/ask/answer.py: prepare).

Its own table, not a column on `requests`, for the reason `request_channels` is one
(migration 0069): the ingest freezes the columns of the tables it reads. The pipeline's
login gets no grant here. Older questions get no row and count, as they always did.

Written by hand.

Revision ID: 0070
Revises: 0069
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0070"
down_revision: str | None = "0069"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Route's values on 2026-12-25 (src/ava/metadata/vocabulary.py); a new route needs a
# migration widening this list.
ROUTES = (
    "agent",
    "secrets",
    "other_account",
    "advice",
    "off_topic",
    "about_what",
    "about_how",
    "about_who",
    "holding_value",
    "holdings_list",
    "owed_total",
    "greeting",
    "thanks",
    "no_words",
)
LISTED = ", ".join(f"'{route}'" for route in ROUTES)


def upgrade() -> None:
    op.create_table(
        "request_routes",
        sa.Column(
            "request_id",
            sa.Uuid(),
            sa.ForeignKey("requests.request_id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("route", sa.String(40), nullable=False),
        sa.CheckConstraint(f"route IN ({LISTED})", name="request_route"),
    )
    # DELETE as for request_channels (0069): an owner's deletion cascades from requests.
    op.execute("GRANT SELECT, INSERT, DELETE ON request_routes TO ava_app")


def downgrade() -> None:
    op.drop_table("request_routes")
