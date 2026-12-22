"""The Google Sheet (A6a, D62): a person's connected sheet, their live A1 code, and the
write queue, plus the trigger that makes a sheet due when something it shows changes.

- `sheet_connections`: one per person. The sheet's id is sealed with the person's data key
  (src/ava/crypto.py), so the operator can't read it and deleting the key shreds it, backups
  included. It keeps the two tabs' ids, the sheet's own theme and language, its status and
  a hash of the last write.
- `sheet_link_codes`: the person's one live A1 code, kept only as a keyed hash.
- `sheet_updates`: the queue, one row per person whose sheet is due. It holds no content,
  only times and an error kind, so it is the one person's table without row-level
  security: the loop in Yosan's API reads every due row before scoping to each person
  (tests/ava/database/test_row_security.py lists it as left out on purpose).

`mark_sheet_due` debounces: each change makes the sheet due 30 seconds later, but never
more than 2 minutes after the first change still waiting, and a row waiting out a retry
keeps its time. It runs as the table owner (SECURITY DEFINER) so a change made under any
scope still finds the person's connection. The triggers cover what the tabs show: holdings,
their amounts and kinds, the person's home currency and time zone, and the sheet's own
language and theme. A price refresh queues every sheet from Python (src/ava/sheet/queue.py),
listing them with `connected_sheet_people`, which returns ids only.

`feature` gains `google_sheet`, the sheet's own opt-in (D49). Written by hand.

Revision ID: 0038
Revises: 0037
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0038"
down_revision: str | None = "0037"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OWN_ROWS = "ava_scope_kind() = 'user' AND user_id = ava_scope_owner()"  # as 0031
FEATURES_BEFORE = ("assets",)
FEATURES_AFTER = (*FEATURES_BEFORE, "google_sheet")
THEMES = ("mot", "dun", "ddo", "ff4")
LANGUAGES = ("id", "en", "ja")
STATUSES = ("connected", "lost", "paused")
DUE_TABLES = ("holdings", "holding_amounts", "custom_holding_kinds")

MARK_DUE_FUNCTION = """
CREATE FUNCTION mark_sheet_due(person uuid) RETURNS void
LANGUAGE sql SECURITY DEFINER SET search_path = public AS $$
    INSERT INTO sheet_updates (user_id, due_at, first_change_at, tries)
    SELECT person, now() + interval '30 seconds', now(), 0
    WHERE EXISTS (
        SELECT 1 FROM sheet_connections WHERE user_id = person AND status = 'connected'
    )
    ON CONFLICT (user_id) DO UPDATE SET due_at = CASE
        WHEN sheet_updates.tries > 0 THEN sheet_updates.due_at
        ELSE least(now() + interval '30 seconds',
                   sheet_updates.first_change_at + interval '2 minutes')
    END
$$
"""

# Who has a connected sheet, for the price refresh's spread: ids only, read past row-level
# security the way the queue itself is (src/ava/sheet/queue.py, queue_refresh).
CONNECTED_FUNCTION = """
CREATE FUNCTION connected_sheet_people() RETURNS SETOF uuid
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
    SELECT user_id FROM sheet_connections WHERE status = 'connected' ORDER BY user_id
$$
"""

ROWS_CHANGED_FUNCTION = """
CREATE FUNCTION sheet_rows_changed() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP <> 'DELETE' THEN
        PERFORM mark_sheet_due(NEW.user_id);
    END IF;
    IF TG_OP = 'DELETE' OR (TG_OP = 'UPDATE' AND OLD.user_id <> NEW.user_id) THEN
        PERFORM mark_sheet_due(OLD.user_id);
    END IF;
    RETURN NULL;
END
$$
"""


def _check(name: str, values: tuple[str, ...]) -> str:
    allowed = ", ".join(f"'{value}'" for value in values)
    return f"{name} IN ({allowed})"


def _owner_column(*, primary_key: bool) -> sa.Column[object]:
    return sa.Column(
        "user_id",
        sa.Uuid(),
        sa.ForeignKey("users.user_id", ondelete="CASCADE"),
        primary_key=primary_key,
    )


def _create_tables() -> None:
    op.create_table(
        "sheet_connections",
        _owner_column(primary_key=True),
        sa.Column("sealed_sheet_id", sa.LargeBinary(), nullable=False),
        sa.Column("summary_tab_id", sa.Integer(), nullable=False),
        sa.Column("holdings_tab_id", sa.Integer(), nullable=False),
        sa.Column("theme", sa.String(3), nullable=False),
        sa.Column("language", sa.String(2), nullable=False),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("lost_reason", sa.String(20), nullable=True),
        sa.Column("connected_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("written_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("lost_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("written_hash", sa.LargeBinary(), nullable=True),
        sa.CheckConstraint(_check("theme", THEMES), name="sheet_theme"),
        sa.CheckConstraint(_check("language", LANGUAGES), name="sheet_language"),
        sa.CheckConstraint(_check("status", STATUSES), name="sheet_status"),
    )
    op.create_table(
        "sheet_link_codes",
        _owner_column(primary_key=True),
        sa.Column("code_hash", sa.LargeBinary(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "sheet_updates",
        _owner_column(primary_key=True),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("first_change_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("tries", sa.Integer(), nullable=False),
        sa.Column("failing_since", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.String(20), nullable=True),
    )
    op.create_index("sheet_updates_by_due", "sheet_updates", ["due_at"])


def upgrade() -> None:
    op.drop_constraint("feature", "feature_choices", type_="check")
    op.create_check_constraint("feature", "feature_choices", _check("feature", FEATURES_AFTER))
    _create_tables()
    for table in ("sheet_connections", "sheet_link_codes"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY owner_only ON {table} TO ava_app USING ({OWN_ROWS})")
    op.execute(
        "GRANT SELECT, INSERT, UPDATE, DELETE "
        "ON sheet_connections, sheet_link_codes, sheet_updates TO ava_app"
    )
    op.execute(MARK_DUE_FUNCTION)
    op.execute(CONNECTED_FUNCTION)
    op.execute(ROWS_CHANGED_FUNCTION)
    for table in DUE_TABLES:
        op.execute(
            f"CREATE TRIGGER {table}_sheet_due AFTER INSERT OR UPDATE OR DELETE ON {table} "
            "FOR EACH ROW EXECUTE FUNCTION sheet_rows_changed()"
        )
    op.execute(
        "CREATE TRIGGER users_sheet_due AFTER UPDATE OF home_currency, time_zone ON users "
        "FOR EACH ROW WHEN ((OLD.home_currency, OLD.time_zone) "
        "IS DISTINCT FROM (NEW.home_currency, NEW.time_zone)) "
        "EXECUTE FUNCTION sheet_rows_changed()"
    )
    op.execute(
        "CREATE TRIGGER sheet_connections_sheet_due "
        "AFTER UPDATE OF language, theme ON sheet_connections "
        "FOR EACH ROW WHEN ((OLD.language, OLD.theme) IS DISTINCT FROM (NEW.language, NEW.theme)) "
        "EXECUTE FUNCTION sheet_rows_changed()"
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER sheet_connections_sheet_due ON sheet_connections")
    op.execute("DROP TRIGGER users_sheet_due ON users")
    for table in DUE_TABLES:
        op.execute(f"DROP TRIGGER {table}_sheet_due ON {table}")
    op.execute("DROP FUNCTION sheet_rows_changed()")
    op.execute("DROP FUNCTION connected_sheet_people()")
    op.execute("DROP FUNCTION mark_sheet_due(uuid)")
    op.drop_table("sheet_updates")
    op.drop_table("sheet_link_codes")
    op.drop_table("sheet_connections")
    op.execute("DELETE FROM feature_choices WHERE feature = 'google_sheet'")
    op.drop_constraint("feature", "feature_choices", type_="check")
    op.create_check_constraint("feature", "feature_choices", _check("feature", FEATURES_BEFORE))
