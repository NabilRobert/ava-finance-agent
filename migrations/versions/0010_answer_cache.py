"""The answer cache: owner data versions kept by triggers, and the cached answers.

A trigger on ledger_entries and on attachments raises the owner's version on
every insert, update or delete, so a cached answer can never match once the
owner's data has changed (phase 4, "Answer cache"). Written by hand.

Numbered 0010 because slice 5 (the web app) takes 0009 on its own branch.
Whichever of the two merges second points `down_revision` at the other.

Revision ID: 0010
Revises: 0008
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0010"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OWNER_KIND_CHECK = "owner_kind IN ('user', 'business')"

BUMP_FUNCTION = """
CREATE FUNCTION bump_owner_data_version(kind text, id uuid) RETURNS void
LANGUAGE sql AS $$
    INSERT INTO owner_data_versions (owner_kind, owner_id, version) VALUES (kind, id, 1)
    ON CONFLICT (owner_kind, owner_id)
    DO UPDATE SET version = owner_data_versions.version + 1
$$
"""

# An entry belongs to a person (user_id) or to a business (business_id), never both. An
# update bumps the new owner, and the old one too if the row moved between owners.
ENTRY_TRIGGER_FUNCTION = """
CREATE FUNCTION entries_changed() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP <> 'DELETE' THEN
        PERFORM bump_owner_data_version(
            CASE WHEN NEW.user_id IS NULL THEN 'business' ELSE 'user' END,
            coalesce(NEW.user_id, NEW.business_id));
    END IF;
    IF TG_OP = 'DELETE' OR (TG_OP = 'UPDATE'
            AND (OLD.user_id, OLD.business_id) IS DISTINCT FROM (NEW.user_id, NEW.business_id)) THEN
        PERFORM bump_owner_data_version(
            CASE WHEN OLD.user_id IS NULL THEN 'business' ELSE 'user' END,
            coalesce(OLD.user_id, OLD.business_id));
    END IF;
    RETURN NULL;
END
$$
"""

ATTACHMENT_TRIGGER_FUNCTION = """
CREATE FUNCTION attachments_changed() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP <> 'DELETE' THEN
        PERFORM bump_owner_data_version(NEW.owner_kind, NEW.owner_id);
    END IF;
    IF TG_OP = 'DELETE' OR (TG_OP = 'UPDATE'
            AND (OLD.owner_kind, OLD.owner_id) IS DISTINCT FROM (NEW.owner_kind, NEW.owner_id)) THEN
        PERFORM bump_owner_data_version(OLD.owner_kind, OLD.owner_id);
    END IF;
    RETURN NULL;
END
$$
"""


def _owner_columns() -> list[sa.Column[object]]:
    return [
        sa.Column("owner_kind", sa.String(length=20), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
    ]


def upgrade() -> None:
    op.create_table(
        "owner_data_versions",
        *_owner_columns(),
        sa.Column("version", sa.BigInteger(), nullable=False),
        sa.CheckConstraint(OWNER_KIND_CHECK, name="content_owner_kind"),
        sa.PrimaryKeyConstraint("owner_kind", "owner_id"),
    )
    op.create_table(
        "answer_cache",
        *_owner_columns(),
        sa.Column("cache_key", sa.String(length=64), nullable=False),
        sa.Column("response", postgresql.JSONB(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(OWNER_KIND_CHECK, name="content_owner_kind"),
        sa.PrimaryKeyConstraint("owner_kind", "owner_id", "cache_key"),
    )
    op.execute(
        "GRANT SELECT, INSERT, UPDATE, DELETE ON owner_data_versions, answer_cache TO ava_app"
    )
    for statement in (BUMP_FUNCTION, ENTRY_TRIGGER_FUNCTION, ATTACHMENT_TRIGGER_FUNCTION):
        op.execute(statement)
    op.execute(
        "CREATE TRIGGER entries_bump_owner_version AFTER INSERT OR UPDATE OR DELETE "
        "ON ledger_entries FOR EACH ROW EXECUTE FUNCTION entries_changed()"
    )
    op.execute(
        "CREATE TRIGGER attachments_bump_owner_version AFTER INSERT OR UPDATE OR DELETE "
        "ON attachments FOR EACH ROW EXECUTE FUNCTION attachments_changed()"
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER attachments_bump_owner_version ON attachments")
    op.execute("DROP TRIGGER entries_bump_owner_version ON ledger_entries")
    op.execute("DROP FUNCTION attachments_changed()")
    op.execute("DROP FUNCTION entries_changed()")
    op.execute("DROP FUNCTION bump_owner_data_version(text, uuid)")
    op.drop_table("answer_cache")
    op.drop_table("owner_data_versions")
