"""Migration 0091 goes down and up again (D156): a step failed as `advised` goes back to a
passed check, and a question kept with the `saving_tips` route to `agent`, which the older
CHECKs take; up again, both can be kept once more."""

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
    " VALUES (:request, 'ask', 'failed', now(), 1, now())"
)
ADD_STEP = (
    "INSERT INTO steps (step_id, request_id, attempt, step_kind, status, error_type, latency_ms,"
    " input_tokens, output_tokens, estimated_cost_microusd, started_at, schema_version,"
    " updated_at) VALUES (gen_random_uuid(), :request, 1, 'grounding_check', 'failed',"
    " 'advised', 1, 0, 0, 0, now(), 1, now())"
)
ADD_ROUTE = "INSERT INTO request_routes (request_id, route) VALUES (:request, 'saving_tips')"
KEPT = (
    "SELECT steps.status || ' ' || coalesce(steps.error_type, '-') || ' ' || route"
    " FROM steps JOIN request_routes USING (request_id) WHERE request_id = :request"
)
KEEP_AGAIN = (
    "UPDATE steps SET status = 'failed', error_type = 'advised' WHERE request_id = :request;"
    " UPDATE request_routes SET route = 'saving_tips' WHERE request_id = :request"
)


async def _run(database: str, *statements: str) -> object:
    engine = create_async_engine(database_url("ava_owner", database))
    try:
        async with engine.begin() as connection:
            result = None
            for statement in statements:
                result = await connection.execute(text(statement), {"request": REQUEST})
            return result.scalar() if result is not None and result.returns_rows else None
    finally:
        await engine.dispose()


def test_advised_and_saving_tips_go_down_as_before_and_up_again(template_database: str) -> None:
    name = f"ava_0091_{uuid.uuid4().hex[:8]}"
    create = f'CREATE DATABASE "{name}" TEMPLATE "{template_database}" OWNER ava_owner'
    asyncio.run(run_as_admin(create))
    config = Config(str(REPO_ROOT / "alembic.ini"))
    config.attributes["database_url"] = database_url("ava_owner", name)
    try:
        asyncio.run(_run(name, ADD_REQUEST, ADD_STEP, ADD_ROUTE))
        command.downgrade(config, "0090")
        kept_below = asyncio.run(_run(name, KEPT))
        command.upgrade(config, "0091")
        again = asyncio.run(_run(name, *KEEP_AGAIN.split("; "), KEPT))
    finally:
        asyncio.run(run_as_admin(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
    assert kept_below == "succeeded - agent"
    assert again == "failed advised saving_tips"
