"""Migration 0078 goes down with a plan refusal kept: it becomes daily_limit, the nearest
older reason, and the paid periods table goes; it then comes up again."""

import asyncio
import uuid

from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from ..conftest import REPO_ROOT, database_url, run_as_admin

REQUEST = uuid.uuid4()
PLAN_REFUSAL = (
    "INSERT INTO requests (request_id, kind, status, refusal_reason, started_at,"
    " schema_version, updated_at)"
    " VALUES (:request, 'ask', 'refused', 'question_limit', now(), 1, now())"
)
REASON = "SELECT refusal_reason FROM requests WHERE request_id = :request"


async def _run(database: str, statement: str) -> object:
    engine = create_async_engine(database_url("ava_owner", database))
    try:
        async with engine.begin() as connection:
            result = await connection.execute(text(statement), {"request": REQUEST})
            return result.scalar() if result.returns_rows else None
    finally:
        await engine.dispose()


def test_0078_goes_down_with_a_plan_refusal_kept_as_daily_limit(template_database: str) -> None:
    name = f"ava_0078_{uuid.uuid4().hex[:8]}"
    create = f'CREATE DATABASE "{name}" TEMPLATE "{template_database}" OWNER ava_owner'
    asyncio.run(run_as_admin(create))
    config = Config(str(REPO_ROOT / "alembic.ini"))
    config.attributes["database_url"] = database_url("ava_owner", name)
    try:
        asyncio.run(_run(name, PLAN_REFUSAL))
        command.downgrade(config, "0077")
        reason = asyncio.run(_run(name, REASON))
        has_table = asyncio.run(_run(name, "SELECT to_regclass('paid_periods') IS NOT NULL"))
        command.upgrade(config, "head")
    finally:
        asyncio.run(run_as_admin(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
    assert (reason, has_table) == ("daily_limit", False)
