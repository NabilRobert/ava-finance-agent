"""Migrations 0089 and 0090 go down and up again: a question kept with D155's
`recipe_question` or `recipe_second_look` route goes back to `agent`, which the older CHECK
takes; up again, it can be kept once more."""

import asyncio
import uuid

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from ..conftest import REPO_ROOT, database_url, run_as_admin

REQUEST = uuid.uuid4()
ADD_REQUEST = (
    "INSERT INTO requests (request_id, kind, status, started_at, schema_version, updated_at)"
    " VALUES (:request, 'ask', 'succeeded', now(), 1, now())"
)
ADD_ROUTE = "INSERT INTO request_routes (request_id, route) VALUES (:request, :route)"
ROUTE_OF = "SELECT route FROM request_routes WHERE request_id = :request"
KEEP_AGAIN = "UPDATE request_routes SET route = :route WHERE request_id = :request"


async def _run(database: str, statement: str, route: str = "") -> object:
    engine = create_async_engine(database_url("ava_owner", database))
    try:
        async with engine.begin() as connection:
            result = await connection.execute(text(statement), {"request": REQUEST, "route": route})
            return result.scalar() if result.returns_rows else None
    finally:
        await engine.dispose()


@pytest.mark.parametrize(
    ("revision", "below", "route"),
    [("0089", "0088", "recipe_question"), ("0090", "0089", "recipe_second_look")],
)
def test_a_recipe_route_goes_down_as_agent_and_up_again(
    template_database: str, revision: str, below: str, route: str
) -> None:
    name = f"ava_{revision}_{uuid.uuid4().hex[:8]}"
    create = f'CREATE DATABASE "{name}" TEMPLATE "{template_database}" OWNER ava_owner'
    asyncio.run(run_as_admin(create))
    config = Config(str(REPO_ROOT / "alembic.ini"))
    config.attributes["database_url"] = database_url("ava_owner", name)
    try:
        asyncio.run(_run(name, ADD_REQUEST))
        asyncio.run(_run(name, ADD_ROUTE, route))
        command.downgrade(config, below)
        kept_below = asyncio.run(_run(name, ROUTE_OF))
        command.upgrade(config, revision)
        asyncio.run(_run(name, KEEP_AGAIN, route))
        again = asyncio.run(_run(name, ROUTE_OF))
    finally:
        asyncio.run(run_as_admin(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
    assert kept_below == "agent"
    assert again == route
