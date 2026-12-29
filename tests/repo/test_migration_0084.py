"""Migration 0084 goes down and up again with the people kept: the mark of a return WhatsApp
hasn't told goes and comes back, and Ava's login may write it."""

import asyncio
import uuid

from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from ..conftest import REPO_ROOT, database_url, run_as_admin

PERSON = uuid.uuid4()
ADD_PERSON = "INSERT INTO users (user_id, created_at) VALUES (:person, now())"
COUNT_PERSON = "SELECT count(*) FROM users WHERE user_id = :person"
HAS_COLUMN = (
    "SELECT EXISTS (SELECT FROM information_schema.columns"
    " WHERE table_name = 'payment_requests' AND column_name = 'whatsapp_return_due_at')"
)
MAY_WRITE = (
    "SELECT has_column_privilege('ava_app', 'payment_requests', 'whatsapp_return_due_at', 'UPDATE')"
)


async def _run(database: str, statement: str) -> object:
    engine = create_async_engine(database_url("ava_owner", database))
    try:
        async with engine.begin() as connection:
            values = {"person": PERSON} if ":person" in statement else {}
            result = await connection.execute(text(statement), values)
            return result.scalar() if result.returns_rows else None
    finally:
        await engine.dispose()


def test_0084_goes_down_and_up_and_keeps_the_people(template_database: str) -> None:
    name = f"ava_0084_{uuid.uuid4().hex[:8]}"
    create = f'CREATE DATABASE "{name}" TEMPLATE "{template_database}" OWNER ava_owner'
    asyncio.run(run_as_admin(create))
    config = Config(str(REPO_ROOT / "alembic.ini"))
    config.attributes["database_url"] = database_url("ava_owner", name)
    try:
        asyncio.run(_run(name, ADD_PERSON))
        command.downgrade(config, "0083")
        has_column_below = asyncio.run(_run(name, HAS_COLUMN))
        command.upgrade(config, "0084")
        has_column = asyncio.run(_run(name, HAS_COLUMN))
        may_write = asyncio.run(_run(name, MAY_WRITE))
        people = asyncio.run(_run(name, COUNT_PERSON))
    finally:
        asyncio.run(run_as_admin(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
    assert (has_column_below, has_column, may_write, people) == (False, True, True, 1)
