"""Holdings in Ask (slice A4, D54, D56): the `find_holdings` step, the `no_advice` grader,
and the answer cache's version raised when a person's holdings or assets switch change.

Each vocabulary is text with a CHECK constraint listing its values, so a new value replaces
the constraint, as 0014 and 0032 did. The cache key holds the owner's data version (0010):
its triggers cover entries and attachments, so these add the same on `holdings`,
`holding_amounts` and `feature_choices`, which always belong to one person (`user_id`).
Without them a cached answer about holdings would outlive a new amount or switching off.
Written by hand.

Revision ID: 0035
Revises: 0034
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0035"
down_revision: str | None = "0034"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

STEP_KINDS_BEFORE = (
    "gate", "cache_lookup", "route", "find_entries", "search_help", "list_photos", "generate",
    "grounding_check", "check_file", "shrink", "encrypt", "store", "parse", "correct",
    "categorise", "judge",
)  # fmt: skip
STEP_KINDS_AFTER = (*STEP_KINDS_BEFORE, "find_holdings")
GRADERS_BEFORE = (
    "grounded", "numbers_from_tools", "no_leak", "draft_kept", "category_kept", "judge",
)  # fmt: skip
GRADERS_AFTER = (*GRADERS_BEFORE, "no_advice")
VERSIONED_TABLES = ("holdings", "holding_amounts", "feature_choices")

# A person's row changed: raise that person's version (bump_owner_data_version, 0010).
TRIGGER_FUNCTION = """
CREATE FUNCTION person_rows_changed() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP <> 'DELETE' THEN
        PERFORM bump_owner_data_version('user', NEW.user_id);
    END IF;
    IF TG_OP = 'DELETE' OR (TG_OP = 'UPDATE' AND OLD.user_id <> NEW.user_id) THEN
        PERFORM bump_owner_data_version('user', OLD.user_id);
    END IF;
    RETURN NULL;
END
$$
"""


def _replace_check(table: str, name: str, values: tuple[str, ...]) -> None:
    allowed = ", ".join(f"'{value}'" for value in values)
    op.drop_constraint(name, table, type_="check")
    op.create_check_constraint(name, table, f"{name} IN ({allowed})")


def upgrade() -> None:
    _replace_check("steps", "step_kind", STEP_KINDS_AFTER)
    _replace_check("grades", "grader", GRADERS_AFTER)
    op.execute(TRIGGER_FUNCTION)
    for table in VERSIONED_TABLES:
        op.execute(
            f"CREATE TRIGGER {table}_bump_version AFTER INSERT OR UPDATE OR DELETE ON {table} "
            "FOR EACH ROW EXECUTE FUNCTION person_rows_changed()"
        )


def downgrade() -> None:
    for table in VERSIONED_TABLES:
        op.execute(f"DROP TRIGGER {table}_bump_version ON {table}")
    op.execute("DROP FUNCTION person_rows_changed()")
    _replace_check("grades", "grader", GRADERS_BEFORE)
    _replace_check("steps", "step_kind", STEP_KINDS_BEFORE)
