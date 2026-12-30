"""Code rules that switch themselves off (D157): `request_routes.rule` and
`code_rule_switches`.

Each code answer's request now names its rule: the kind of answer code wrote (a recipe's
total, a comparison, the saving tips, a guard rail's refusal, ...). The model's answers and
older rows have none. `code_rule_switches` holds one row a rule once anything happened to
it: whether it is off, whether this count's one alert went, from when answers are counted,
who changed it last, and the counts then. Numbers only: no text and no person. A guard rail
can never be off (a CHECK). Ava's login reads and writes it; it has no row-level security,
since a rule is everyone's.

Both rule columns are text with a CHECK listing the values, as routes are (0070). A
migration is a snapshot, so the lists are written out rather than read from the enum;
tests/repo/test_every_code_rule_is_stored.py fails if a rule is missing.

The downgrade drops the table and the column, and the switches and rules with them.

Written by hand.

Revision ID: 0092
Revises: 0091
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0092"
down_revision: str | None = "0091"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

RULES = (
    "where_went", "plain_question", "recipe_total", "recipe_count", "recipe_biggest",
    "recipe_last", "recipe_list", "recipe_compare", "recipe_share", "recipe_average",
    "recipe_follow_up", "second_look", "holdings", "saving_tips", "secrets", "other_account",
    "advice", "off_topic",
)  # fmt: skip
GUARD_RAILS = ("advice", "off_topic", "other_account", "secrets")
SWITCHED_BY = ("watch", "operator")
RULE_CHARS = 40  # as every stored vocabulary (ava/metadata/tables.py: _vocabulary)


def _listed(values: Sequence[str]) -> str:
    return ", ".join(f"'{value}'" for value in values)


def upgrade() -> None:
    op.add_column("request_routes", sa.Column("rule", sa.String(RULE_CHARS), nullable=True))
    op.create_check_constraint("code_rule", "request_routes", f"rule IN ({_listed(RULES)})")
    op.create_index("request_routes_by_rule", "request_routes", ["rule"])
    op.create_table(
        "code_rule_switches",
        sa.Column("rule", sa.String(RULE_CHARS), primary_key=True),
        sa.Column("is_off", sa.Boolean(), nullable=False),
        sa.Column("is_alerted", sa.Boolean(), nullable=False),
        sa.Column("counted_from", sa.DateTime(timezone=True), nullable=True),
        sa.Column("changed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("changed_by", sa.String(RULE_CHARS), nullable=False),
        sa.Column("answers", sa.Integer(), nullable=False),
        sa.Column("failed_checks", sa.Integer(), nullable=False),
        sa.Column("thumbs_down", sa.Integer(), nullable=False),
        sa.Column("people", sa.Integer(), nullable=False),
        sa.CheckConstraint(f"rule IN ({_listed(RULES)})", name="code_rule"),
        sa.CheckConstraint(f"changed_by IN ({_listed(SWITCHED_BY)})", name="switched_by"),
        sa.CheckConstraint(
            f"NOT is_off OR rule NOT IN ({_listed(GUARD_RAILS)})", name="guard_rails_stay_on"
        ),
    )
    op.execute("GRANT SELECT, INSERT, UPDATE ON code_rule_switches TO ava_app")


def downgrade() -> None:
    op.drop_table("code_rule_switches")
    op.drop_index("request_routes_by_rule", table_name="request_routes")
    op.drop_constraint("code_rule", "request_routes", type_="check")
    op.drop_column("request_routes", "rule")
