"""Row-level security on the content tables (D38, rule 3, as in the tracker).

Ava already filters every query by the owner from the request; these policies are the
second wall, so a query that forgets its filter returns nothing instead of someone
else's rows. Ava's login (`ava_app`) sees a row only when it belongs to the owner the
transaction is scoped to (`src/ava/database/owner_scope.py: scope_to`, which sets three
transaction-local settings). With no scope, it sees none of these rows.

The owner's login owns the tables, so it isn't subject to the policies: the migrations
and the daily jobs work across owners. No login has BYPASSRLS (ops/db/roles.sql).

Identity tables (users, businesses, memberships, approvals, agreement acceptances) and
the shared ones (help pages, model spend, idempotency keys) stay outside: the gates read
them before they know whose request it is. Written by hand.

Revision ID: 0021
Revises: 0020
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0021"
down_revision: str | None = "0020"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# nullif: once a scoped transaction ends, the setting reads '' on that connection, not NULL.
FUNCTIONS = (
    """CREATE FUNCTION ava_scope_kind() RETURNS text LANGUAGE sql STABLE
    AS $$ SELECT nullif(current_setting('ava.owner_kind', true), '') $$""",
    """CREATE FUNCTION ava_scope_owner() RETURNS uuid LANGUAGE sql STABLE
    AS $$ SELECT nullif(current_setting('ava.owner_id', true), '')::uuid $$""",
    """CREATE FUNCTION ava_scope_user() RETURNS uuid LANGUAGE sql STABLE
    AS $$ SELECT nullif(current_setting('ava.user_id', true), '')::uuid $$""",
)  # one statement each: asyncpg runs one command per statement

OWNER_COLUMNS = "owner_kind = ava_scope_kind() AND owner_id = ava_scope_owner()"
# A person's own records have no business; a business's records carry its id.
USER_OR_BUSINESS = """CASE ava_scope_kind()
    WHEN 'user' THEN user_id = ava_scope_owner() AND business_id IS NULL
    WHEN 'business' THEN business_id = ava_scope_owner()
    ELSE false
END"""
# An Ask thread is one person's, also inside a business (D37).
OWN_THREAD = """user_id = ava_scope_user() AND CASE ava_scope_kind()
    WHEN 'user' THEN user_id = ava_scope_owner() AND business_id IS NULL
    WHEN 'business' THEN business_id = ava_scope_owner()
    ELSE false
END"""

# Ask threads are sealed with the person's own key, also inside a business (D37).
OWNER_OR_OWN_KEY = f"({OWNER_COLUMNS}) OR (owner_kind = 'user' AND owner_id = ava_scope_user())"

POLICIES = {
    "attachments": OWNER_COLUMNS,
    "category_words": OWNER_COLUMNS,
    "owner_keys": OWNER_OR_OWN_KEY,
    "owner_data_versions": OWNER_COLUMNS,
    "answer_cache": OWNER_COLUMNS,
    "ledger_entries": USER_OR_BUSINESS,
    "entry_drafts": USER_OR_BUSINESS,
    "chat_messages": OWN_THREAD,
}


def upgrade() -> None:
    for function in FUNCTIONS:
        op.execute(function)
    for table, condition in POLICIES.items():
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY owner_only ON {table} TO ava_app USING ({condition})")


def downgrade() -> None:
    for table in POLICIES:
        op.execute(f"DROP POLICY owner_only ON {table}")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
    op.execute("DROP FUNCTION ava_scope_kind(), ava_scope_owner(), ava_scope_user()")
