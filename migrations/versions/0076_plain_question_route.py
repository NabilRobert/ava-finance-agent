"""The route `plain_question` (D125): code read every word of a common money question and
answered it with no model. Kept in `request_routes` like every route, so the admin sees
which questions code answered; it still counts towards the day's questions. The route is
text with a CHECK listing its values, so the new value replaces that constraint, as 0071
did for refusal reasons.

Revises 0072, the head on main. Migrations 0073 and 0074 (feat/whatsapp-assets) and 0075
(feat/less-ai) land before this branch does; when they are merged in, this revises the
last of them, and lists any route 0075 adds.

Written by hand.

Revision ID: 0076
Revises: 0072
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0076"
down_revision: str | None = "0072"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ROUTES_BEFORE = (
    "agent", "secrets", "other_account", "advice", "off_topic", "about_what", "about_how",
    "about_who", "holding_value", "holdings_list", "owed_total", "greeting", "thanks",
    "no_words",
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
