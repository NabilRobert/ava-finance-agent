"""Migration 0092 goes down and up again with the routes kept: the rule column and the
switches table go and come back, and Ava's login may read, add and change switches but not
delete them (D157)."""

import asyncio
import uuid

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from ..conftest import REPO_ROOT, database_url, run_as_admin

REQUEST = uuid.uuid4()
ADD_ROUTE = (
    "INSERT INTO requests (request_id, kind, status, started_at, schema_version, updated_at) "
    "VALUES (:request, 'ask', 'succeeded', now(), 1, now()); "
)
ADD_ROUTE_ROW = "INSERT INTO request_routes (request_id, route) VALUES (:request, 'agent')"
COUNT_ROUTES = "SELECT count(*) FROM request_routes WHERE request_id = :request"
HAS_TABLE = "SELECT to_regclass('code_rule_switches') IS NOT NULL"
HAS_RULE = (
    "SELECT count(*) = 1 FROM information_schema.columns "
    "WHERE table_name = 'request_routes' AND column_name = 'rule'"
)
MAY_READ = "SELECT has_table_privilege('ava_app', 'code_rule_switches', 'SELECT')"
MAY_ADD = "SELECT has_table_privilege('ava_app', 'code_rule_switches', 'INSERT')"
MAY_CHANGE = "SELECT has_table_privilege('ava_app', 'code_rule_switches', 'UPDATE')"
MAY_DELETE = "SELECT has_table_privilege('ava_app', 'code_rule_switches', 'DELETE')"


async def _run(database: str, statement: str) -> object:
    engine = create_async_engine(database_url("ava_owner", database))
    try:
        async with engine.begin() as connection:
            values = {"request": REQUEST} if ":request" in statement else {}
            result = await connection.execute(text(statement), values)
            return result.scalar() if result.returns_rows else None
    finally:
        await engine.dispose()


def test_0092_goes_down_and_up_and_keeps_the_routes(template_database: str) -> None:
    name = f"ava_0092_{uuid.uuid4().hex[:8]}"
    create = f'CREATE DATABASE "{name}" TEMPLATE "{template_database}" OWNER ava_owner'
    asyncio.run(run_as_admin(create))
    config = Config(str(REPO_ROOT / "alembic.ini"))
    config.attributes["database_url"] = database_url("ava_owner", name)
    below = ScriptDirectory.from_config(config).get_revision("0092").down_revision
    assert isinstance(below, str)
    try:
        asyncio.run(_run(name, ADD_ROUTE))
        asyncio.run(_run(name, ADD_ROUTE_ROW))
        command.downgrade(config, below)
        below_found = [asyncio.run(_run(name, check)) for check in (HAS_TABLE, HAS_RULE)]
        command.upgrade(config, "0092")
        checks = (HAS_TABLE, HAS_RULE, MAY_READ, MAY_ADD, MAY_CHANGE, MAY_DELETE)
        found = [asyncio.run(_run(name, check)) for check in checks]
        routes = asyncio.run(_run(name, COUNT_ROUTES))
    finally:
        asyncio.run(run_as_admin(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
    assert below_found == [False, False]
    assert found == [True, True, True, True, True, False]
    assert routes == 1
