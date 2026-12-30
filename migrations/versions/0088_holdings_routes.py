"""Holdings questions code answers (D155): two routes.

`net_worth`: a net worth question, which the holdings rows answer now (the agent did).
`plain_holdings`: a holdings question code read whole and answered with no model.
Kept in `request_routes` like every route, so "Yosan at work" counts code's holdings answers
as code's (D150). The route is text with a CHECK listing its values, so the new values
replace that constraint, as 0085 did.

A migration is a snapshot, so the list is written out rather than read from 0085 or the
Route enum; tests/repo/test_every_route_is_stored.py fails if a route is missing.

Written by hand.

Revision ID: 0088
Revises: 0087
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0088"
down_revision: str | None = "0087"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ROUTES_BEFORE = (
    "agent", "secrets", "other_account", "advice", "off_topic", "about_what", "about_how",
    "about_who", "holding_value", "holdings_list", "owed_total", "greeting", "thanks",
    "no_words", "help_delete", "help_receipt", "help_currency", "help_budget", "plain_question",
    "plan_question",
)  # fmt: skip
ROUTES_AFTER = (*ROUTES_BEFORE, "net_worth", "plain_holdings")


def _replace_check(routes: tuple[str, ...]) -> None:
    allowed = ", ".join(f"'{route}'" for route in routes)
    op.drop_constraint("request_route", "request_routes", type_="check")
    op.create_check_constraint("request_route", "request_routes", f"route IN ({allowed})")


def upgrade() -> None:
    _replace_check(ROUTES_AFTER)


def downgrade() -> None:
    # Before D155 the agent answered net worth, and some of these holdings questions too;
    # the others went to the holdings rows, which a stored route can no longer tell apart.
    op.execute(
        "UPDATE request_routes SET route = 'agent' WHERE route IN ('net_worth', 'plain_holdings')"
    )
    _replace_check(ROUTES_BEFORE)
