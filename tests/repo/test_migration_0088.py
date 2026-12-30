"""Migration 0088 goes down and up again: a question kept with D155's `net_worth` or
`plain_holdings` route goes back to `agent`, which the older CHECK takes; up again, both
routes can be kept once more."""

import asyncio
import uuid

from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from ..conftest import REPO_ROOT, database_url, run_as_admin

NET_WORTH, PLAIN = uuid.uuid4(), uuid.uuid4()
ADD_REQUEST = (
    "INSERT INTO requests (request_id, kind, status, started_at, schema_version, updated_at)"
    " VALUES (:request, 'ask', 'succeeded', now(), 1, now())"
)
ADD_ROUTE = "INSERT INTO request_routes (request_id, route) VALUES (:request, :route)"
ROUTE_OF = "SELECT route FROM request_routes WHERE request_id = :request"
KEEP_AGAIN = "UPDATE request_routes SET route = :route WHERE request_id = :request"


async def _run(database: str, statement: str, request: uuid.UUID, route: str = "") -> object:
    engine = create_async_engine(database_url("ava_owner", database))
    try:
        async with engine.begin() as connection:
            result = await connection.execute(text(statement), {"request": request, "route": route})
            return result.scalar() if result.returns_rows else None
    finally:
        await engine.dispose()


def _routes(name: str) -> tuple[object, object]:
    return asyncio.run(_run(name, ROUTE_OF, NET_WORTH)), asyncio.run(_run(name, ROUTE_OF, PLAIN))


def test_0088_goes_down_with_both_routes_as_agent_and_up_again(template_database: str) -> None:
    name = f"ava_0088_{uuid.uuid4().hex[:8]}"
    create = f'CREATE DATABASE "{name}" TEMPLATE "{template_database}" OWNER ava_owner'
    asyncio.run(run_as_admin(create))
    config = Config(str(REPO_ROOT / "alembic.ini"))
    config.attributes["database_url"] = database_url("ava_owner", name)
    kept = ((NET_WORTH, "net_worth"), (PLAIN, "plain_holdings"))
    try:
        for request, route in kept:
            asyncio.run(_run(name, ADD_REQUEST, request))
            asyncio.run(_run(name, ADD_ROUTE, request, route))
        command.downgrade(config, "0087")
        below = _routes(name)
        command.upgrade(config, "0088")
        for request, route in kept:
            asyncio.run(_run(name, KEEP_AGAIN, request, route))
        again = _routes(name)
    finally:
        asyncio.run(run_as_admin(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
    assert below == ("agent", "agent")
    assert again == ("net_worth", "plain_holdings")
