"""The route `plain_question` (D125): code read every word of a common money question and
answered it with no model. Kept in `request_routes` like every route, so the admin sees
which questions code answered; it still counts towards the day's questions. The route is
text with a CHECK listing its values, so the new value replaces that constraint, as 0071
did for refusal reasons.

Revises 0076 (D127's asset drafts). 0075 (D124) widened the same CHECK with four help
routes: they are listed here too, or this would refuse them. A migration is a snapshot, so
the list is written out rather than read from 0075 or the Route enum;
tests/repo/test_every_route_is_stored.py fails if a route is missing.

Written by hand.

Revision ID: 0077
Revises: 0076
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0077"
down_revision: str | None = "0076"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ROUTES_BEFORE = (
    "agent", "secrets", "other_account", "advice", "off_topic", "about_what", "about_how",
    "about_who", "holding_value", "holdings_list", "owed_total", "greeting", "thanks",
    "no_words", "help_delete", "help_receipt", "help_currency", "help_budget",
)  # fmt: skip
ROUTES_AFTER = (*ROUTES_BEFORE, "plain_question")


def _replace_check(routes: tuple[str, ...]) -> None:
    allowed = ", ".join(f"'{route}'" for route in routes)
    op.drop_constraint("request_route", "request_routes", type_="check")
    op.create_check_constraint("request_route", "request_routes", f"route IN ({allowed})")


def upgrade() -> None:
    _replace_check(ROUTES_AFTER)


def downgrade() -> None:
    # Before D125 the agent answered these questions.
    op.execute("UPDATE request_routes SET route = 'agent' WHERE route = 'plain_question'")
    _replace_check(ROUTES_BEFORE)
