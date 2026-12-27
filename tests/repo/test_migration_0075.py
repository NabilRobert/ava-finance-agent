"""Migration 0075 keeps a rollback safe: the version before it, which knows nothing of
`taught_by` or `is_category_guessed`, still saves corrections and drafts against the new
tables, because both columns have a server default and the upsert's key is unchanged."""

import asyncio
import uuid

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from ..conftest import database_url, run_as_admin

OWNER = uuid.uuid4()
# The previous version's correction, as src/ava/entries/categories.py wrote it at d1bb57c3.
PREVIOUS_CORRECTION = (
    "INSERT INTO category_words (owner_kind, owner_id, word, category, updated_at)"
    " VALUES ('user', :owner, 'mixue', :category, now())"
    " ON CONFLICT (owner_kind, owner_id, word)"
    " DO UPDATE SET category = excluded.category, updated_at = excluded.updated_at"
)
SAVED = "SELECT category, taught_by FROM category_words WHERE owner_id = :owner"
NEW_COLUMNS = (
    "SELECT table_name, column_default IS NOT NULL, is_nullable FROM information_schema.columns"
    " WHERE (table_name, column_name) IN"
    " (('category_words', 'taught_by'), ('entry_drafts', 'is_category_guessed'))"
    " ORDER BY table_name"
)


async def _run_on_a_copy(template_database: str, statements: list[str]) -> list[tuple[object, ...]]:
    """Runs the statements on a fresh copy of the migrated database; returns the last one's rows."""
    name = f"ava_0075_{uuid.uuid4().hex[:8]}"
    await run_as_admin(f'CREATE DATABASE "{name}" TEMPLATE "{template_database}" OWNER ava_owner')
    engine = create_async_engine(database_url("ava_owner", name))
    try:
        async with engine.begin() as connection:
            for statement in statements[:-1]:
                await connection.execute(text(statement), {"owner": OWNER, "category": "Makan"})
            rows = await connection.execute(text(statements[-1]), {"owner": OWNER})
            return [tuple(row) for row in rows.all()]
    finally:
        await engine.dispose()
        await run_as_admin(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


def test_0075_the_previous_version_still_saves_a_correction(template_database: str) -> None:
    saved = asyncio.run(
        _run_on_a_copy(template_database, [PREVIOUS_CORRECTION, PREVIOUS_CORRECTION, SAVED])
    )
    assert saved == [("Makan", "correction")]


def test_0075_new_columns_have_the_defaults_the_previous_version_relies_on(
    template_database: str,
) -> None:
    columns = asyncio.run(_run_on_a_copy(template_database, [NEW_COLUMNS]))
    assert columns == [("category_words", True, "NO"), ("entry_drafts", True, "NO")]
