"""Migration 0085 goes down and up again: a question kept with the `plan_question` route
(D147) goes back to `agent`, which answered such questions before, so the older CHECK takes
it; and up again the route can be kept once more."""

import asyncio
import uuid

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
ADD_ROUTE = "INSERT INTO request_routes (request_id, route) VALUES (:request, 'plan_question')"
ROUTE_OF = "SELECT route FROM request_routes WHERE request_id = :request"
KEEP_AGAIN = "UPDATE request_routes SET route = 'plan_question' WHERE request_id = :request"


async def _run(database: str, statement: str) -> object:
    engine = create_async_engine(database_url("ava_owner", database))
    try:
        async with engine.begin() as connection:
            result = await connection.execute(text(statement), {"request": REQUEST})
            return result.scalar() if result.returns_rows else None
    finally:
        await engine.dispose()


def test_0085_goes_down_with_plan_questions_as_agent_and_up_again(template_database: str) -> None:
    name = f"ava_0085_{uuid.uuid4().hex[:8]}"
    create = f'CREATE DATABASE "{name}" TEMPLATE "{template_database}" OWNER ava_owner'
    asyncio.run(run_as_admin(create))
    config = Config(str(REPO_ROOT / "alembic.ini"))
    config.attributes["database_url"] = database_url("ava_owner", name)
    try:
        asyncio.run(_run(name, ADD_REQUEST))
        asyncio.run(_run(name, ADD_ROUTE))
        command.downgrade(config, "0084")
        route_below = asyncio.run(_run(name, ROUTE_OF))
        command.upgrade(config, "0085")
        asyncio.run(_run(name, KEEP_AGAIN))
        route_again = asyncio.run(_run(name, ROUTE_OF))
    finally:
        asyncio.run(run_as_admin(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
    assert (route_below, route_again) == ("agent", "plan_question")


COUNT_ONE = (
    "INSERT INTO plan_question_counts (day, topic, outcome, count)"
    " VALUES ('2027-03-01', 'price', 'answered', 1)"
)
COUNTS = "SELECT count(*) FROM plan_question_counts"


def test_0085_keeps_counts_and_drops_them_going_down(template_database: str) -> None:
    name = f"ava_0085_{uuid.uuid4().hex[:8]}"
    create = f'CREATE DATABASE "{name}" TEMPLATE "{template_database}" OWNER ava_owner'
    asyncio.run(run_as_admin(create))
    config = Config(str(REPO_ROOT / "alembic.ini"))
    config.attributes["database_url"] = database_url("ava_owner", name)
    try:
        asyncio.run(_run(name, COUNT_ONE))
        command.downgrade(config, "0084")
        command.upgrade(config, "0085")
        counted_again = asyncio.run(_run(name, COUNTS))
    finally:
        asyncio.run(run_as_admin(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
    assert counted_again == 0
