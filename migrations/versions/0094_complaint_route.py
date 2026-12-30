"""Complaints about Yosan answered by code (D158): the route `complaint`, and its rule.

"aplikasinya gak bisa dibuka" now gets a fixed line that points to a report, kept as its own
route so "Yosan at work" can count it. Only the route is stored, as for every question, never
that text. The answer is a code rule too (D157), so it can be switched off. All three columns
are text with a CHECK listing their values, so the new value replaces each, as 0091 did.

A migration is a snapshot, so the lists are written out rather than read from the enums;
tests/repo/test_every_route_is_stored.py and test_every_code_rule_is_stored.py fail if a
value is missing.

Written by hand.

Revision ID: 0094
Revises: 0093
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0094"
down_revision: str | None = "0093"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ROUTES_BEFORE = (
    "agent", "secrets", "other_account", "advice", "off_topic", "about_what", "about_how",
    "about_who", "holding_value", "holdings_list", "owed_total", "greeting", "thanks",
    "no_words", "help_delete", "help_receipt", "help_currency", "help_budget", "plain_question",
    "plan_question", "net_worth", "plain_holdings", "recipe_question", "recipe_second_look",
    "saving_tips",
)  # fmt: skip
RULES_BEFORE = (
    "where_went", "plain_question", "recipe_total", "recipe_count", "recipe_biggest",
    "recipe_last", "recipe_list", "recipe_compare", "recipe_share", "recipe_average",
    "recipe_follow_up", "second_look", "holdings", "saving_tips", "secrets", "other_account",
    "advice", "off_topic",
)  # fmt: skip
ADDED = "complaint"
RULE_TABLES = ("request_routes", "code_rule_switches")


def _replace(name: str, table: str, column: str, values: Sequence[str]) -> None:
    allowed = ", ".join(f"'{value}'" for value in values)
    op.drop_constraint(name, table, type_="check")
    op.create_check_constraint(name, table, f"{column} IN ({allowed})")


def upgrade() -> None:
    _replace("request_route", "request_routes", "route", (*ROUTES_BEFORE, ADDED))
    for table in RULE_TABLES:
        _replace("code_rule", table, "rule", (*RULES_BEFORE, ADDED))


def downgrade() -> None:
    # Before this, a complaint went to the agent, which has no rule.
    op.execute("DELETE FROM code_rule_switches WHERE rule = 'complaint'")
    op.execute("UPDATE request_routes SET rule = NULL WHERE rule = 'complaint'")
    op.execute("UPDATE request_routes SET route = 'agent' WHERE route = 'complaint'")
    for table in RULE_TABLES:
        _replace("code_rule", table, "rule", RULES_BEFORE)
    _replace("request_route", "request_routes", "route", ROUTES_BEFORE)
