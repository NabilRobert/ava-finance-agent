"""Less AI (D123, D124): kept guesses told apart from corrections, and help routes.

`category_words.taught_by` says how a word was taught: 'correction' (the person changed the
category) or 'guess' (they kept the model's guess). Every row before this is a correction,
so the column's default fills them. Only corrections count toward the shared words (D81).

`entry_drafts.is_category_guessed` marks a draft whose category the model chose, so saving
it unchanged teaches Yosan the name (src/ava/entries/taught_words.py). Drafts already
waiting get false: nothing is learned from them.

Neither table is read by the pipeline's ingest, and both keep their row security (0021)
and grants.

D124: four routes for how-to questions answered from the help page with no model join the
CHECK on `request_routes` (0070): help_delete, help_receipt, help_currency, help_budget.
Written by hand.

Revision ID: 0075
Revises: 0074
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0075"
down_revision: str | None = "0074"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TAUGHT_BY = ("correction", "guess")  # TaughtBy's values on 2026-12-27
ROUTES_BEFORE = (
    "agent", "secrets", "other_account", "advice", "off_topic", "about_what", "about_how",
    "about_who", "holding_value", "holdings_list", "owed_total", "greeting", "thanks",
    "no_words",
)  # fmt: skip
HELP_ROUTES = ("help_delete", "help_receipt", "help_currency", "help_budget")


def _replace_route_check(routes: tuple[str, ...]) -> None:
    allowed = ", ".join(f"'{route}'" for route in routes)
    op.drop_constraint("request_route", "request_routes", type_="check")
    op.create_check_constraint("request_route", "request_routes", f"route IN ({allowed})")


def upgrade() -> None:
    listed = ", ".join(f"'{value}'" for value in TAUGHT_BY)
    op.add_column(
        "category_words",
        sa.Column("taught_by", sa.String(20), nullable=False, server_default="correction"),
    )
    op.create_check_constraint("taught_by", "category_words", f"taught_by IN ({listed})")
    op.add_column(
        "entry_drafts",
        sa.Column("is_category_guessed", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    _replace_route_check((*ROUTES_BEFORE, *HELP_ROUTES))


def downgrade() -> None:
    # A question without a route row counts toward the daily limit, as these did.
    listed = ", ".join(f"'{route}'" for route in HELP_ROUTES)
    op.execute(f"DELETE FROM request_routes WHERE route IN ({listed})")
    _replace_route_check(ROUTES_BEFORE)
    # Without the column a kept guess would read as a correction, and count toward D81.
    op.execute("DELETE FROM category_words WHERE taught_by = 'guess'")
    op.drop_column("entry_drafts", "is_category_guessed")
    op.drop_constraint("taught_by", "category_words", type_="check")
    op.drop_column("category_words", "taught_by")
