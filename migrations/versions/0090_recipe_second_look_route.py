"""Entries questions code answered after a second look (D155): the `recipe_second_look`
route.

When the first reading leaves nothing to answer, code looks once more (small talk left out,
a slip read as the one word it is near) before the AI. Keeping that apart from
`recipe_question` counts how each question ended, first look, second look or AI, from the
routes alone: no text, no person. "Yosan at work" counts it as code's, as it does 0089's.
The route is text with a CHECK listing its values, so the new value replaces that
constraint, as 0089 did.

A migration is a snapshot, so the list is written out rather than read from 0089 or the
Route enum; tests/repo/test_every_route_is_stored.py fails if a route is missing.

Written by hand.

Revision ID: 0090
Revises: 0089
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0090"
down_revision: str | None = "0089"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ROUTES_BEFORE = (
    "agent", "secrets", "other_account", "advice", "off_topic", "about_what", "about_how",
    "about_who", "holding_value", "holdings_list", "owed_total", "greeting", "thanks",
    "no_words", "help_delete", "help_receipt", "help_currency", "help_budget", "plain_question",
    "plan_question", "net_worth", "plain_holdings", "recipe_question",
)  # fmt: skip
ROUTES_AFTER = (*ROUTES_BEFORE, "recipe_second_look")


def _replace_check(routes: tuple[str, ...]) -> None:
    allowed = ", ".join(f"'{route}'" for route in routes)
    op.drop_constraint("request_route", "request_routes", type_="check")
    op.create_check_constraint("request_route", "request_routes", f"route IN ({allowed})")


def upgrade() -> None:
    _replace_check(ROUTES_AFTER)


def downgrade() -> None:
    # Before the second look, the agent answered these questions.
    op.execute("UPDATE request_routes SET route = 'agent' WHERE route = 'recipe_second_look'")
    _replace_check(ROUTES_BEFORE)
