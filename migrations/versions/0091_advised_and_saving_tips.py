"""Advice by code (D156): the error type `advised` and the route `saving_tips`.

A model answer that advises on an investment or a loan now gets the no-advice line under it
and fails its grounding check as `advised`, so it is never cached and the failures can be
counted apart from ungrounded ones. Saving tips ("gimana biar hemat") are answered by code
from the month's biggest categories and kept apart as their own route. Both columns are text
with a CHECK listing their values, so each new value replaces its constraint, as 0006 and 0090
did. One migration holds both so the branch takes a single number.

A migration is a snapshot, so the lists are written out rather than read from 0006, 0090 or
the enums; tests/repo/test_every_route_is_stored.py fails if a route is missing.

Written by hand.

Revision ID: 0091
Revises: 0090
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0091"
down_revision: str | None = "0090"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ERROR_TYPES_BEFORE = (
    "timeout", "model_error", "tool_error", "database_error", "empty_retrieval",
    "ungrounded", "injection_blocked", "cancelled",
)  # fmt: skip
ERROR_TYPES_AFTER = (*ERROR_TYPES_BEFORE, "advised")
ROUTES_BEFORE = (
    "agent", "secrets", "other_account", "advice", "off_topic", "about_what", "about_how",
    "about_who", "holding_value", "holdings_list", "owed_total", "greeting", "thanks",
    "no_words", "help_delete", "help_receipt", "help_currency", "help_budget", "plain_question",
    "plan_question", "net_worth", "plain_holdings", "recipe_question", "recipe_second_look",
)  # fmt: skip
ROUTES_AFTER = (*ROUTES_BEFORE, "saving_tips")


def _replace_error_types(error_types: tuple[str, ...]) -> None:
    allowed = ", ".join(f"'{error_type}'" for error_type in error_types)
    op.drop_constraint("error_type", "steps", type_="check")
    op.create_check_constraint("error_type", "steps", f"error_type IN ({allowed})")


def _replace_routes(routes: tuple[str, ...]) -> None:
    allowed = ", ".join(f"'{route}'" for route in routes)
    op.drop_constraint("request_route", "request_routes", type_="check")
    op.create_check_constraint("request_route", "request_routes", f"route IN ({allowed})")


def upgrade() -> None:
    _replace_error_types(ERROR_TYPES_AFTER)
    _replace_routes(ROUTES_AFTER)


def downgrade() -> None:
    # Before these, an advising answer passed its check and the agent gave saving tips.
    op.execute(
        "UPDATE steps SET status = 'succeeded', error_type = NULL WHERE error_type = 'advised'"
    )
    op.execute("UPDATE request_routes SET route = 'agent' WHERE route = 'saving_tips'")
    _replace_error_types(ERROR_TYPES_BEFORE)
    _replace_routes(ROUTES_BEFORE)
