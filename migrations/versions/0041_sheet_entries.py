"""The sheet's Catatan and Per bulan tabs (sheet 2.1, section 2), and where an entry came from.

- `feature` gains `google_sheet_entries`, the tabs' own opt-in (D49): off by default, so
  people already connected re-accept nothing.
- `sheet_connections` gains the two tabs' ids (empty while the tabs are off or not yet
  copied) and `entries_written_hash`, the hash of their last write: a price refresh then
  sends no Catatan write, and a new entry sends no Ringkasan write.
- `ledger_entries` and `entry_drafts` gain `source`, "telegram" or "web" (D63). A draft
  carries it to its entry. Older entries stay empty: nothing is guessed.
- A personal entry added, changed or deleted makes the sheet due, through 0038's
  `mark_sheet_due`, but only while the person's newest `google_sheet_entries` choice is
  on (`mark_entries_sheet_due`). A business entry (no `user_id`) never does. Renaming a
  person's own category moves their entries (src/ava/custom_categories.py), so it fires
  too. So does a receipt attached or deleted: Catatan marks which entries have one.

Written by hand.

Revision ID: 0041
Revises: 0040
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0041"
down_revision: str | None = "0040"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

FEATURES_BEFORE = ("assets", "google_sheet")
FEATURES_AFTER = (*FEATURES_BEFORE, "google_sheet_entries")
SOURCES = ("telegram", "web")
SOURCE_TABLES = ("ledger_entries", "entry_drafts")

# SECURITY DEFINER, as mark_sheet_due: an entry or receipt saved under any scope reads the
# person's choice.
MARK_ENTRIES_DUE_FUNCTION = """
CREATE FUNCTION mark_entries_sheet_due(person uuid) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
BEGIN
    IF (SELECT is_on FROM feature_choices
        WHERE user_id = person AND feature = 'google_sheet_entries'
        ORDER BY chosen_at DESC LIMIT 1) THEN
        PERFORM mark_sheet_due(person);
    END IF;
END
$$
"""

ENTRIES_CHANGED_FUNCTION = """
CREATE FUNCTION sheet_entries_changed() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
DECLARE
    person uuid;
BEGIN
    FOREACH person IN ARRAY ARRAY[
        CASE WHEN TG_OP <> 'DELETE' THEN NEW.user_id END,
        CASE WHEN TG_OP <> 'INSERT' THEN OLD.user_id END
    ] LOOP
        CONTINUE WHEN person IS NULL;
        PERFORM mark_entries_sheet_due(person);
    END LOOP;
    RETURN NULL;
END
$$
"""

# A receipt names its entry, not its person: the person is the entry's (none for a business
# entry). A receipt deleted with its entry finds no entry, but the entry's own trigger fired.
RECEIPT_CHANGED_FUNCTION = """
CREATE FUNCTION sheet_receipt_changed() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
DECLARE
    entry uuid;
BEGIN
    FOREACH entry IN ARRAY ARRAY[
        CASE WHEN TG_OP <> 'DELETE' THEN NEW.entry_id END,
        CASE WHEN TG_OP <> 'INSERT' THEN OLD.entry_id END
    ] LOOP
        PERFORM mark_entries_sheet_due(user_id) FROM ledger_entries
        WHERE entry_id = entry AND user_id IS NOT NULL;
    END LOOP;
    RETURN NULL;
END
$$
"""


def _check(name: str, values: tuple[str, ...]) -> str:
    allowed = ", ".join(f"'{value}'" for value in values)
    return f"{name} IN ({allowed})"


def upgrade() -> None:
    op.drop_constraint("feature", "feature_choices", type_="check")
    op.create_check_constraint("feature", "feature_choices", _check("feature", FEATURES_AFTER))
    op.add_column("sheet_connections", sa.Column("entries_tab_id", sa.Integer(), nullable=True))
    op.add_column("sheet_connections", sa.Column("monthly_tab_id", sa.Integer(), nullable=True))
    op.add_column(
        "sheet_connections", sa.Column("entries_written_hash", sa.LargeBinary(), nullable=True)
    )
    for table in SOURCE_TABLES:
        op.add_column(table, sa.Column("source", sa.String(10), nullable=True))
        op.create_check_constraint("entry_source", table, _check("source", SOURCES))
    op.execute(MARK_ENTRIES_DUE_FUNCTION)
    op.execute(ENTRIES_CHANGED_FUNCTION)
    op.execute(
        "CREATE TRIGGER ledger_entries_sheet_due "
        "AFTER INSERT OR UPDATE OR DELETE ON ledger_entries "
        "FOR EACH ROW EXECUTE FUNCTION sheet_entries_changed()"
    )
    op.execute(RECEIPT_CHANGED_FUNCTION)
    op.execute(
        "CREATE TRIGGER attachments_sheet_due "
        "AFTER INSERT OR UPDATE OF entry_id OR DELETE ON attachments "
        "FOR EACH ROW EXECUTE FUNCTION sheet_receipt_changed()"
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER attachments_sheet_due ON attachments")
    op.execute("DROP FUNCTION sheet_receipt_changed()")
    op.execute("DROP TRIGGER ledger_entries_sheet_due ON ledger_entries")
    op.execute("DROP FUNCTION sheet_entries_changed()")
    op.execute("DROP FUNCTION mark_entries_sheet_due(uuid)")
    for table in SOURCE_TABLES:
        op.drop_constraint("entry_source", table, type_="check")
        op.drop_column(table, "source")
    for column in ("entries_written_hash", "monthly_tab_id", "entries_tab_id"):
        op.drop_column("sheet_connections", column)
    op.execute("DELETE FROM feature_choices WHERE feature = 'google_sheet_entries'")
    op.drop_constraint("feature", "feature_choices", type_="check")
    op.create_check_constraint("feature", "feature_choices", _check("feature", FEATURES_BEFORE))
