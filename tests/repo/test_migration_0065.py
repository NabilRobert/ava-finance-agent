"""Migration 0065 (D103) undone and done again on a copy of the test database: what 0064's
code can't read is put back the way 0064 kept it, bonds as Lainnya and a bonds draft's kind
asked again, its saved changes included (bug 109)."""

import asyncio
import uuid

from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from ..conftest import REPO_ROOT, database_url, run_as_admin

USER = uuid.uuid4()
SEED = (
    "INSERT INTO users (user_id, created_at, approval_status) VALUES (:user, now(), 'approved')",
    "INSERT INTO holdings (holding_id, user_id, side, kind, name, unit, added_on, created_at)"
    " VALUES (gen_random_uuid(), :user, 'owned', 'bonds', 'SBN', 'IDR', current_date, now())",
    "INSERT INTO holding_drafts (draft_id, request_id, user_id, side, kind, name, unit, on_day,"
    " created_at, changes) VALUES (gen_random_uuid(), gen_random_uuid(), :user, 'owned',"
    " 'savings', 'tapped', 'IDR', current_date, now(), '{\"kind\": \"bonds\", \"name\": \"x\"}')",
)
AFTER_DOWNGRADE = (
    "SELECT (SELECT kind FROM holdings), (SELECT changes FROM holding_drafts)",
    "SELECT to_regclass('kind_liquidity') IS NULL",
)


async def _run(database: str, statements: tuple[str, ...]) -> list[tuple[object, ...]]:
    engine = create_async_engine(database_url("ava_owner", database))
    rows: list[tuple[object, ...]] = []
    try:
        async with engine.begin() as connection:
            for statement in statements:
                result = await connection.execute(text(statement), {"user": USER})
                if result.returns_rows:
                    rows.append(tuple(result.one()))
    finally:
        await engine.dispose()
    return rows


def test_0065_undone_leaves_nothing_0064_cannot_read_and_applies_again(
    template_database: str,
) -> None:
    name = f"ava_0065_{uuid.uuid4().hex[:8]}"
    create = f'CREATE DATABASE "{name}" TEMPLATE "{template_database}" OWNER ava_owner'
    asyncio.run(run_as_admin(create))
    config = Config(str(REPO_ROOT / "alembic.ini"))
    config.attributes["database_url"] = database_url("ava_owner", name)
    try:
        asyncio.run(_run(name, SEED))
        command.downgrade(config, "0064")
        kinds, table_gone = asyncio.run(_run(name, AFTER_DOWNGRADE))
        assert kinds == ("other", {"name": "x"})
        assert table_gone == (True,)
        command.upgrade(config, "head")
    finally:
        asyncio.run(run_as_admin(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
