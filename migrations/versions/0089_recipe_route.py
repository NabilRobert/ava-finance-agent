"""Entries questions code answers by recipe (D155): the `recipe_question` route.

Kept in `request_routes` like every route, so "Yosan at work" counts these answers as code's
(D150). Only answered while AVA_QUESTION_RECIPES_ON is set. The route is text with a CHECK
listing its values, so the new value replaces that constraint, as 0088 did.

A migration is a snapshot, so the list is written out rather than read from 0088 or the
Route enum; tests/repo/test_every_route_is_stored.py fails if a route is missing.

Written by hand.

Revision ID: 0089
Revises: 0088
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0089"
down_revision: str | None = "0088"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ROUTES_BEFORE = (
    "agent", "secrets", "other_account", "advice", "off_topic", "about_what", "about_how",
    "about_who", "holding_value", "holdings_list", "owed_total", "greeting", "thanks",
    "no_words", "help_delete", "help_receipt", "help_currency", "help_budget", "plain_question",
    "plan_question", "net_worth", "plain_holdings",
)  # fmt: skip
ROUTES_AFTER = (*ROUTES_BEFORE, "recipe_question")


def _replace_check(routes: tuple[str, ...]) -> None:
    allowed = ", ".join(f"'{route}'" for route in routes)
    op.drop_constraint("request_route", "request_routes", type_="check")
    op.create_check_constraint("request_route", "request_routes", f"route IN ({allowed})")


def upgrade() -> None:
    _replace_check(ROUTES_AFTER)


def downgrade() -> None:
    # Before the recipes, the agent answered these questions.
    op.execute("UPDATE request_routes SET route = 'agent' WHERE route = 'recipe_question'")
    _replace_check(ROUTES_BEFORE)
