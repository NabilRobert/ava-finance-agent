"""Migration 0094 goes down and up again (D158): a complaint's request goes back to the
agent's with no rule, its switch is dropped, and both can be kept once more after."""

import asyncio
import uuid

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from ..conftest import REPO_ROOT, database_url, run_as_admin

REQUEST = uuid.uuid4()
ADD_REQUEST = (
    "INSERT INTO requests (request_id, kind, status, started_at, schema_version, updated_at)"
    " VALUES (:request, 'ask', 'succeeded', now(), 1, now())"
)
ADD_ROUTE = (
    "INSERT INTO request_routes (request_id, route, rule)"
    " VALUES (:request, 'complaint', 'complaint')"
)
ADD_SWITCH = (
    "INSERT INTO code_rule_switches (rule, is_off, is_alerted, changed_at, changed_by, answers,"
    " failed_checks, thumbs_down, people)"
    " VALUES ('complaint', true, false, now(), 'operator', 0, 0, 0, 0)"
)
KEPT = (
    "SELECT route || ' ' || coalesce(rule, '-') || ' ' ||"
    " (SELECT count(*) FROM code_rule_switches WHERE rule = 'complaint' OR is_off)"
    " FROM request_routes WHERE request_id = :request"
)
KEEP_AGAIN = (
    "UPDATE request_routes SET route = 'complaint', rule = 'complaint' WHERE request_id = :request"
)


async def _run(database: str, *statements: str) -> object:
    engine = create_async_engine(database_url("ava_owner", database))
    try:
        async with engine.begin() as connection:
            result = None
            for statement in statements:
                values = {"request": REQUEST} if ":request" in statement else {}
                result = await connection.execute(text(statement), values)
            return result.scalar() if result is not None and result.returns_rows else None
    finally:
        await engine.dispose()


def test_a_complaint_goes_down_to_the_agent_and_up_again(template_database: str) -> None:
    name = f"ava_0094_{uuid.uuid4().hex[:8]}"
    create = f'CREATE DATABASE "{name}" TEMPLATE "{template_database}" OWNER ava_owner'
    asyncio.run(run_as_admin(create))
    config = Config(str(REPO_ROOT / "alembic.ini"))
    config.attributes["database_url"] = database_url("ava_owner", name)
    below = ScriptDirectory.from_config(config).get_revision("0094").down_revision
    assert isinstance(below, str)
    try:
        asyncio.run(_run(name, ADD_REQUEST, ADD_ROUTE, ADD_SWITCH))
        command.downgrade(config, below)
        kept_below = asyncio.run(_run(name, KEPT))
        command.upgrade(config, "0094")
        again = asyncio.run(_run(name, KEEP_AGAIN, ADD_SWITCH, KEPT))
    finally:
        asyncio.run(run_as_admin(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
    assert kept_below == "agent - 0"
    assert again == "complaint complaint 1"
